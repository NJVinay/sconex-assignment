import asyncio, aiohttp, time

PROMPTS = [
    "What is machine learning?",
    "Explain REST APIs in simple terms.",
    "What is a neural network?",
    "What is the difference between SQL and NoSQL?",
    "What is Docker?",
    "Explain what an API gateway does.",
    "What is cloud computing?",
    "What is a microservice?",
    "Explain what Kubernetes does in one paragraph.",
    "What is the difference between HTTP and HTTPS?",
]

async def send_request(session, user_id: int, prompt: str):
    start = time.time()
    print(f"[User {user_id}] Sending: '{prompt[:40]}...'")

    async with session.post(
        "http://127.0.0.1:8000/ask",
        params={"prompt": prompt}
    ) as response:
        data = await response.json()
        duration = round(time.time() - start, 2)

        if response.status == 200:
            reply_preview = data["reply"][:60].replace("\n", " ")
            print(f"[User {user_id}] Done in {duration}s -> {reply_preview}...")
        else:
            print(f"[User {user_id}] Failed in {duration}s -> {data}")

async def main():
    print("=" * 60)
    print("Firing 10 concurrent users at FastAPI...")
    print("Only 3 reach Azure at a time (semaphore=3)")
    print("=" * 60)

    overall_start = time.time()

    async with aiohttp.ClientSession() as session:
        tasks = [
            send_request(session, user_id=i+1, prompt=prompt)
            for i, prompt in enumerate(PROMPTS)
        ]
        await asyncio.gather(*tasks)

    total = round(time.time() - overall_start, 2)
    print("=" * 60)
    print(f"All 10 users completed in {total}s")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(main())