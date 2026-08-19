import sys


def main():
    while True:
        try:
            sys.stdout.write("$ ")
            sys.stdout.flush()
            command = input()
            if command == "exit":
                break
            parts = command.split()
            if parts and parts[0] == "echo":
                print(" ".join(parts[1:]))
            else:
                print(f"{command}: command not found")
        except EOFError:
            break


if __name__ == "__main__":
    main()
