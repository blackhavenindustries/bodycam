"""Flag documentary layout issues without changing timestamps in saved plans."""
import sys


def check_documentary(shots):
    problems = []
    if not shots or "start" not in shots[0]:
        problems.append("Open directly on moving incident footage.")
    closing = shots[-1] if shots else {}
    if (closing.get("card_image") != "templates/disclaimer.png"
            or float(closing.get("duration", 0)) != 12 or "start" in closing):
        problems.append("End with the standard 12-second disclaimer.")
    for index, shot in enumerate(shots, 1):
        if index == len(shots) and shot.get("card_image") == "templates/disclaimer.png":
            continue
        if "start" not in shot or shot.get("card_image"):
            problems.append(f"Shot {index} needs moving footage. Use narration or an overlay for context.")
    for message in problems:
        print("Editing review:", message, file=sys.stderr)
    return problems
