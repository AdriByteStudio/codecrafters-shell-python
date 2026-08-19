import os
import subprocess
import sys


def find_executable(name):
    """Search PATH for an executable with the given name."""
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def parse_arguments(line):
    """Parse command line arguments, handling single and double quotes."""
    args = []
    current = []
    in_single_quote = False
    in_double_quote = False
    i = 0
    while i < len(line):
        char = line[i]
        if char == "\\" and not in_single_quote and not in_double_quote:
            # Backslash escaping outside quotes
            i += 1
            if i < len(line):
                current.append(line[i])
        elif char == "\\" and in_double_quote:
            # Backslash inside double quotes - only escapes special chars
            i += 1
            if i < len(line) and line[i] in ('"', '\\', '$', '`'):
                current.append(line[i])
            elif i < len(line):
                current.append('\\')
                current.append(line[i])
        elif char == "'" and not in_double_quote:
            in_single_quote = not in_single_quote
        elif char == '"' and not in_single_quote:
            in_double_quote = not in_double_quote
        elif char == " " and not in_single_quote and not in_double_quote:
            if current:
                args.append("".join(current))
                current = []
        else:
            current.append(char)
        i += 1
    if current:
        args.append("".join(current))
    return args


def main():
    while True:
        try:
            sys.stdout.write("$ ")
            sys.stdout.flush()
            command = input()
            parts = parse_arguments(command)
            if not parts:
                continue
            if parts[0] == "exit":
                break
            elif parts[0] == "echo":
                print(" ".join(parts[1:]))
            elif parts[0] == "pwd":
                print(os.getcwd())
            elif parts[0] == "cd":
                if len(parts) > 1:
                    target = parts[1]
                    if target == "~":
                        target = os.getenv("HOME", "")
                    if target and os.path.isdir(target):
                        os.chdir(target)
                    else:
                        print(f"cd: {target}: No such file or directory")
            elif parts[0] == "type":
                if len(parts) > 1 and parts[1] in ("echo", "exit", "type", "pwd", "cd"):
                    print(f"{parts[1]} is a shell builtin")
                elif len(parts) > 1:
                    executable = find_executable(parts[1])
                    if executable:
                        print(f"{parts[1]} is {executable}")
                    else:
                        print(f"{parts[1]}: not found")
            else:
                executable = find_executable(parts[0])
                if executable:
                    subprocess.run(parts)
                else:
                    print(f"{parts[0]}: command not found")
        except EOFError:
            break


if __name__ == "__main__":
    main()
