import sys


def main():
    while True:
        try:
            sys.stdout.write("$ ")
            sys.stdout.flush()
            command = input()
            if command == "exit":
                break
            print(f"{command}: command not found")
        except EOFError:
            break


if __name__ == "__main__":
    main()
