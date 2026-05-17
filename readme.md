# FastAPI + Azure OpenAI — Concurrent Request Handling

A production-aware backend demonstrating how to serve 10 concurrent users hitting an LLM endpoint without exceeding Azure OpenAI rate limits.

---

## The Problem

When multiple users hit an LLM endpoint simultaneously, two things can go wrong:

1. **Too many requests reach Azure at once** → HTTP 429 (rate limit exceeded)
2. **Requests pile up in memory** → users time out waiting for a response

A naive implementation sends all requests to Azure simultaneously. 
This solution controls exactly how many reach Azure at any given moment.

---

## The Solution

Three layers working together:

### 1. Async FastAPI Endpoint
FastAPI accepts all 10 requests simultaneously without blocking.
No request waits at the server layer — they are all held open concurrently using Python's `async/await` model.

### 2. asyncio.Semaphore
A semaphore with value `3` acts as a gate in front of Azure OpenAI.
Only 3 requests pass through at a time. The remaining 7 are suspended in memory — not blocked, not dropped — and resume the moment a slot frees up.

```python
semaphore = asyncio.Semaphore(3)

async with semaphore:
    response = await call_llm(prompt)
```

This is the core mechanism. The semaphore counter starts at 3.
Each entering request decrements it by 1. When it hits 0, new requests pause. Each completing request increments it back, waking the next waiter.

### 3. Retry with Exponential Backoff + Jitter (Tenacity)
If Azure returns a 429 despite the semaphore (e.g. shared quota limits), the request retries automatically — up to 3 times — with increasing wait times between attempts. Jitter adds randomness so retrying requests don't
all hit Azure at the same moment.

```python
@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential_jitter(initial=1, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
async def call_llm(prompt: str) -> str:
    ...
```

---

## Architecture

```
10 Users (simultaneous)
        │
        ▼
┌─────────────────┐
│  FastAPI async  │  ← accepts all 10 at once, no blocking
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│    Semaphore    │  ← allows only 3 through at a time
│    (limit=3)    │  ← other 7 wait here, suspended in memory
└────────┬────────┘
         │ (3 at a time)
         ▼
┌─────────────────┐
│  call_llm()     │  ← retries on failure with backoff + jitter
│  + @retry       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Azure OpenAI   │  ← never receives more than 3 concurrent calls
│  (gpt-4o)       │
└─────────────────┘
```

---

## Why Not Redis Caching?

Each user sends a unique prompt — cache hit rate is 0%.
A cache lookup on every request adds latency with zero benefit.
Caching is valuable when multiple users ask identical questions.
For this use case, it is unnecessary overhead.

---

## Project Structure

```
├── main.py               # FastAPI app with semaphore + retry logic
├── test_concurrent.py    # Simulates 10 concurrent users
├── requirements.txt      # All dependencies with pinned versions
├── .env                  # API keys — not committed to Git
├── .gitignore            # Excludes .env from version control
└── README.md             # This file
```

---

## Setup

**1. Clone the repo**
```bash
git clone <your-repo-url>
cd sconex-assignment
```

**2. Install dependencies**
```bash
pip install -r requirements.txt
```

**3. Create `.env` file**
```env
AZURE_OPENAI_API_KEY=your_key_here
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=your-deployment-name
AZURE_OPENAI_API_VERSION=2024-02-01
```

**4. Start the server**
```bash
uvicorn main:app --reload
```

**5. Test single request**
```
http://127.0.0.1:8000/docs
```

**6. Simulate 10 concurrent users**
```bash
python test_concurrent.py
```

---

## Live Test Results

```
============================================================
Firing 10 concurrent users at FastAPI...
Only 3 reach Azure at a time (semaphore=3)
============================================================
[User 1]  Done in 3.08s  ← Batch 1 (slots 1-3)
[User 3]  Done in 3.08s  ← Batch 1
[User 7]  Done in 5.27s  ← Batch 1
[User 2]  Done in 5.55s  ← Batch 2 (slots freed)
[User 8]  Done in 6.99s  ← Batch 2
[User 4]  Done in 7.70s  ← Batch 2
[User 6]  Done in 7.98s  ← Batch 3
[User 5]  Done in 8.93s  ← Batch 3
[User 10] Done in 9.74s  ← Batch 3
[User 9]  Done in 9.83s  ← Batch 3
============================================================
All 10 users completed in 9.83s — 0 failures
============================================================
```

All 10 fired simultaneously. All 10 returned successfully.
The semaphore batched them into groups of 3, visible in the timing.

---

## Scalability Note

This architecture is designed for the 10-user assignment scope.
For 500+ concurrent users, the next layer would introduce:
- A message queue (Celery + Redis) to persist requests outside memory
- Multiple FastAPI instances behind a load balancer
- Azure API Management for infrastructure-level rate limiting across deployments
```