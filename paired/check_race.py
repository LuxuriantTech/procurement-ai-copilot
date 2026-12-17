import verify

if __name__ == "__main__":
    with verify.serve(verify.COPILOT / "data/offers.json") as url:
        verify.browser("race.cjs", url, timeout=25)
