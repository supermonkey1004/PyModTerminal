import time

frames = [
    """
      O
     /|\\
     / \\
    """,
    """
      O
     \\|/
      |
     / \\
    """,
    """
      O
     /|\\
      |
     / \\
    """,
    """
      O
     \\|/
     / \\
    """
]

print("ASCII Animator")
print("Press Ctrl+C to stop")

try:
    while True:
        for frame in frames:
            print("\n" * 30)
            print(frame)
            time.sleep(0.3)

except KeyboardInterrupt:
    print("Animation stopped!")
