import os
import sys


def main():
    while True:
        try:
            sys.stdout.write("$ ")
            sys.stdout.flush()
            command = input()
            parts = command.split()
            if not parts:
                continue
            if parts[0] == "exit":
                break
            elif parts[0] == "echo":
                print(" ".join(parts[1:]))
            elif parts[0] == "type":
                if len(parts) > 1 and parts[1] in ("echo", "exit", "type"):
                    print(f"{parts[1]} is a shell builtin")
                elif len(parts) > 1:
                    # Search PATH for executable
                    found = False
                    for directory in os.environ.get("PATH", "").split(os.pathsep):
                        path = os.path.join(directory, parts[1])
                        if os.path.isfile(path) and os.access(path, os.X_OK):
                            print(f"{parts[1]} is {path}")
                            found = True
                            break
                    if not found:
                        print(f"{parts[1]}: not found")
            else:
                print(f"{command}: command not found")
        except EOFError:
            break


if __name__ == "__main__":
    main()
