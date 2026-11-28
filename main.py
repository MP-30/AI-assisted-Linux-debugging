from fastapi import FastAPI, HTTPException

from lda.llm import DebugUnavailable, llm_debug
from lda.summary import full_summary

app = FastAPI(title="Linux Debug Assistant")


@app.get("/")
async def to_check():
    return "Hello"


@app.get("/summary")
async def get_summary():
    return await full_summary()


@app.get("/debug")
async def debug():
    summary = await full_summary()
    try:
        return {"analysis": await llm_debug(summary)}
    except DebugUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
