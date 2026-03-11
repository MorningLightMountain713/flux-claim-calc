import os

import uvicorn


def main():
    reload = os.getenv("ENV", "production") != "production"
    uvicorn.run("flux_claim_calc.app:app", host="0.0.0.0", port=8000, reload=reload)


if __name__ == "__main__":
    main()
