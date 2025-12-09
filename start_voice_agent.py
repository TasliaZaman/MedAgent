#!/usr/bin/env python3

import asyncio
import sys
import os
import logging
from dotenv import load_dotenv
from app.services.simple_voice_agent import entrypoint
from livekit.agents import WorkerOptions, cli

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger("medical-agent-startup")

def main():
    # Verify required environment variables
    required_env_vars = [
        "LIVEKIT_URL",
        "LIVEKIT_API_KEY",
        "LIVEKIT_API_SECRET",
        "OPENAI_API_KEY"
    ]

    missing_vars = []
    for var in required_env_vars:
        if not os.getenv(var):
            missing_vars.append(var)

    if missing_vars:
        logger.error(f"Missing required environment variables: {', '.join(missing_vars)}")
        logger.error("Please check your .env file")
        sys.exit(1)

    logger.info("Starting Medical Voice Agent...")
    logger.info(f"LiveKit URL: {os.getenv('LIVEKIT_URL')}")
    logger.info(f"API Key: {os.getenv('LIVEKIT_API_KEY')[:8]}...")

    # Run the voice agent
    try:
        cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
    except KeyboardInterrupt:
        logger.info("Medical Voice Agent stopped by user")
    except Exception as e:
        logger.error(f"Error running Medical Voice Agent: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()