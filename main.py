from fastapi import FastAPI, HTTPException
from dotenv import load_dotenv
from openai import AsyncAzureOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential_jitter, retry_if_exception_type
import asyncio
import os

load_dotenv() 

app = FastAPI() 

client = AsyncAzureOpenAI(
    api_key=os.getenv("AZURE_OPENAI_API_KEY"), 
    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT"), 
    api_version=os.getenv("AZURE_OPENAI_API_VERSION"), 
)

DEPLOYMENT = os.getenv("AZURE_OPENAI_DEPLOYMENT")

semaphore = asyncio.Semaphore(3)

@retry( 
    stop=stop_after_attempt(3),
    wait=wait_exponential_jitter(initial=1, max=10),
    retry=retry_if_exception_type(Exception),
    reraise=True,
)
async def call_llm(prompt: str) -> str:
    response = await client.chat.completions.create(
        model=DEPLOYMENT,
        messages=[
            {"role": "user", "content": prompt}
        ],
        max_tokens=200,
    )
    return response.choices[0].message.content

@app.get("/")
async def root():
    return {"message": "Server is running"}

@app.post("/ask")
async def ask(prompt: str):
    async with semaphore:
        try:
            reply = await call_llm(prompt)
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"LLM call failed after retries: {str(e)}")
            
    return {"prompt": prompt, "reply": reply}