import os
import readline
import subprocess
import sys

# Builtin commands for tab completion
BUILTINS = ["echo", "exit", "type", "pwd", "cd"]


def complete(text, state):
    """Tab completion function for builtin commands and PATH executables."""
    if state == 0:
        # Start with builtin matches
        matches = [b for b in BUILTINS if b.startswith(text)]
        # Add executable matches from PATH
        for directory in os.environ.get("PATH", "").split(os.pathsep):
            try:
                for filename in os.listdir(directory):
                    if filename.startswith(text) and os.access(os.path.join(directory, filename), os.X_OK):
                        if filename not in matches:
                            matches.append(filename)
            except (OSError, PermissionError):
                continue
        complete.matches = sorted(matches)
    if state < len(complete.matches):
        return complete.matches[state]
    return None


def display_matches(substitution, matches, longest_match_length):
    """Custom display function for multiple matches."""
    sys.stdout.write("\n")
    sys.stdout.write("  ".join(matches) + "\n")
    sys.stdout.write(f"$ {readline.get_line_buffer()}")
    sys.stdout.flush()


def find_executable(name):
    """Search PATH for an executable with the given name."""
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        path = os.path.join(directory, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def get_completions(text):
    """Get all matching completions for the given text."""
    matches = [b for b in BUILTINS if b.startswith(text)]
    for directory in os.environ.get("PATH", "").split(os.pathsep):
        try:
            for filename in os.listdir(directory):
                if filename.startswith(text) and os.access(os.path.join(directory, filename), os.X_OK):
                    if filename not in matches:
                        matches.append(filename)
        except (OSError, PermissionError):
            continue
    return sorted(matches)


def read_line():
    """Read a line from stdin, handling TAB completion manually."""
    buffer = ""
    tab_count = 0
    while True:
        char = sys.stdin.read(1)
        if char == "" or char == "\n":
            sys.stdout.write("\n")
            sys.stdout.flush()
            return buffer
        elif char == "\x7f":  # Backspace
            if buffer:
                buffer = buffer[:-1]
                sys.stdout.write("\b \b")
                sys.stdout.flush()
            tab_count = 0
        elif char == "\t":  # TAB
            matches = get_completions(buffer)
            tab_count += 1
            if len(matches) == 1:
                # Unique match - complete it
                completion = matches[0][len(buffer):]
                buffer += completion + " "
                sys.stdout.write(completion + " ")
                sys.stdout.flush()
                tab_count = 0
            elif len(matches) > 1:
                if tab_count == 1:
                    # First TAB with multiple matches - ring bell
                    sys.stdout.write("\x07")
                    sys.stdout.flush()
                elif tab_count >= 2:
                    # Second TAB - display all matches
                    sys.stdout.write("\n")
                    sys.stdout.write("  ".join(matches) + "\n")
                    sys.stdout.write(f"$ {buffer}")
                    sys.stdout.flush()
                    tab_count = 0
            else:
                tab_count = 0
        else:
            buffer += char
            sys.stdout.write(char)
            sys.stdout.flush()
            tab_count = 0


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
            command = read_line()
            parts = parse_arguments(command)
            if not parts:
                continue

            # Check for output redirection
            redirect_file = None
            append_mode = False
            stderr_redirect_file = None
            stderr_append_mode = False
            if ">>" in parts:
                idx = parts.index(">>")
                if idx + 1 < len(parts):
                    redirect_file = parts[idx + 1]
                    append_mode = True
                    parts = parts[:idx]
            elif "1>>" in parts:
                idx = parts.index("1>>")
                if idx + 1 < len(parts):
                    redirect_file = parts[idx + 1]
                    append_mode = True
                    parts = parts[:idx]
            elif ">" in parts:
                idx = parts.index(">")
                if idx + 1 < len(parts):
                    redirect_file = parts[idx + 1]
                    parts = parts[:idx]
            elif "1>" in parts:
                idx = parts.index("1>")
                if idx + 1 < len(parts):
                    redirect_file = parts[idx + 1]
                    parts = parts[:idx]
            if "2>>" in parts:
                idx = parts.index("2>>")
                if idx + 1 < len(parts):
                    stderr_redirect_file = parts[idx + 1]
                    stderr_append_mode = True
                    parts = parts[:idx]
            elif "2>" in parts:
                idx = parts.index("2>")
                if idx + 1 < len(parts):
                    stderr_redirect_file = parts[idx + 1]
                    parts = parts[:idx]

            if parts[0] == "exit":
                break
            elif parts[0] == "echo":
                output = " ".join(parts[1:])
                if redirect_file:
                    with open(redirect_file, "a" if append_mode else "w") as f:
                        f.write(output + "\n")
                else:
                    print(output)
                # Create stderr redirect file even if empty (echo doesn't produce stderr)
                if stderr_redirect_file:
                    open(stderr_redirect_file, "w").close()
            elif parts[0] == "pwd":
                output = os.getcwd()
                if redirect_file:
                    with open(redirect_file, "a" if append_mode else "w") as f:
                        f.write(output + "\n")
                else:
                    print(output)
                if stderr_redirect_file:
                    open(stderr_redirect_file, "w").close()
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
                output = None
                if len(parts) > 1 and parts[1] in ("echo", "exit", "type", "pwd", "cd"):
                    output = f"{parts[1]} is a shell builtin"
                elif len(parts) > 1:
                    executable = find_executable(parts[1])
                    if executable:
                        output = f"{parts[1]} is {executable}"
                    else:
                        output = f"{parts[1]}: not found"
                if output:
                    if redirect_file:
                        with open(redirect_file, "a" if append_mode else "w") as f:
                            f.write(output + "\n")
                    else:
                        print(output)
            else:
                executable = find_executable(parts[0])
                if executable:
                    if redirect_file or stderr_redirect_file:
                        stdout_f = open(redirect_file, "a" if append_mode else "w") if redirect_file else None
                        stderr_f = open(stderr_redirect_file, "a" if stderr_append_mode else "w") if stderr_redirect_file else None
                        try:
                            subprocess.run(parts, stdout=stdout_f, stderr=stderr_f)
                        finally:
                            if stdout_f:
                                stdout_f.close()
                            if stderr_f:
                                stderr_f.close()
                    else:
                        subprocess.run(parts)
                else:
                    print(f"{parts[0]}: command not found")
        except EOFError:
            break


if __name__ == "__main__":
    main()
