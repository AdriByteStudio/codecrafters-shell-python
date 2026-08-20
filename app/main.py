import os
import readline
import subprocess
import sys

# Builtin commands for tab completion
BUILTINS = ["echo", "exit", "type", "pwd", "cd", "complete", "jobs"]

# Store completion specifications: command_name -> script_path
COMPLETIONS = {}

# Background jobs tracking
BACKGROUND_JOBS = {}  # job_number -> {"pid": int, "command": str, "status": str}


def reap_background_jobs():
    """Check for completed background jobs, display only Done entries, and remove them."""
    if not BACKGROUND_JOBS:
        return

    sorted_jobs = sorted(BACKGROUND_JOBS.keys())

    # Check for completed jobs and update their status
    completed_jobs = []
    for job_number in sorted_jobs:
        job = BACKGROUND_JOBS[job_number]
        if job["process"].poll() is not None:
            job["status"] = "Done"
            if job["command"].endswith(" &"):
                job["command"] = job["command"][:-2]
            completed_jobs.append(job_number)

    if not completed_jobs:
        return

    # Recalculate markers among all jobs (including ones about to be removed)
    max_job = max(sorted_jobs)
    second_max = None
    if len(sorted_jobs) > 1:
        second_max = sorted_jobs[-2]

    # Display only completed (Done) jobs
    for job_number in completed_jobs:
        job = BACKGROUND_JOBS[job_number]
        if job_number == max_job:
            marker = "+"
        elif job_number == second_max:
            marker = "-"
        else:
            marker = " "
        status = job["status"].ljust(24)
        print(f"[{job_number}]{marker}  {status}{job['command']}")

    # Remove completed jobs from the job table
    for job_number in completed_jobs:
        del BACKGROUND_JOBS[job_number]


def display_jobs():
    """Display all background jobs (used by the jobs builtin)."""
    if not BACKGROUND_JOBS:
        return

    sorted_jobs = sorted(BACKGROUND_JOBS.keys())

    # Check for completed jobs and update their status
    completed_jobs = []
    for job_number in sorted_jobs:
        job = BACKGROUND_JOBS[job_number]
        if job["process"].poll() is not None:
            job["status"] = "Done"
            if job["command"].endswith(" &"):
                job["command"] = job["command"][:-2]
            completed_jobs.append(job_number)

    # Find current (most recent) and previous (second most recent) jobs
    max_job = max(sorted_jobs)
    second_max = None
    if len(sorted_jobs) > 1:
        second_max = sorted_jobs[-2]

    # Display all jobs and collect completed ones for removal
    remove_after = []
    for job_number in sorted_jobs:
        job = BACKGROUND_JOBS[job_number]
        if job_number == max_job:
            marker = "+"
        elif job_number == second_max:
            marker = "-"
        else:
            marker = " "
        status = job["status"].ljust(24)
        print(f"[{job_number}]{marker}  {status}{job['command']}")
        if job["status"] == "Done":
            remove_after.append(job_number)

    # Remove completed jobs from the job table
    for job_number in remove_after:
        del BACKGROUND_JOBS[job_number]


def is_builtin(cmd_name):
    """Check if a command is a shell builtin."""
    return cmd_name in ("echo", "exit", "type", "pwd", "cd", "complete", "jobs")


def execute_builtin(cmd_parts, stdin_fd=None, stdout_fd=None, stderr_fd=None):
    """Execute a builtin command with optional file descriptor redirection."""
    # Save original file descriptors
    old_stdin = None
    old_stdout = None
    old_stderr = None

    try:
        # Redirect stdin if needed
        if stdin_fd is not None:
            old_stdin = os.dup(0)
            os.dup2(stdin_fd, 0)

        # Redirect stdout if needed
        if stdout_fd is not None:
            old_stdout = os.dup(1)
            os.dup2(stdout_fd, 1)

        # Redirect stderr if needed
        if stderr_fd is not None:
            old_stderr = os.dup(2)
            os.dup2(stderr_fd, 2)

        # Execute the builtin command
        cmd_name = cmd_parts[0]
        output = None

        if cmd_name == "echo":
            output = " ".join(cmd_parts[1:])
            print(output)
        elif cmd_name == "pwd":
            output = os.getcwd()
            print(output)
        elif cmd_name == "type":
            if len(cmd_parts) > 1 and cmd_parts[1] in ("echo", "exit", "type", "pwd", "cd", "complete", "jobs"):
                output = f"{cmd_parts[1]} is a shell builtin"
                print(output)
            elif len(cmd_parts) > 1:
                executable = find_executable(cmd_parts[1])
                if executable:
                    output = f"{cmd_parts[1]} is {executable}"
                    print(output)
                else:
                    output = f"{cmd_parts[1]}: not found"
                    print(output)
        elif cmd_name == "cd":
            if len(cmd_parts) > 1:
                target = cmd_parts[1]
                if target == "~":
                    target = os.getenv("HOME", "")
                if target and os.path.isdir(target):
                    os.chdir(target)
                else:
                    print(f"cd: {target}: No such file or directory")
        elif cmd_name == "complete":
            if len(cmd_parts) > 2 and cmd_parts[1] == "-p":
                cmd_name_arg = cmd_parts[2]
                if cmd_name_arg in COMPLETIONS:
                    script_path = COMPLETIONS[cmd_name_arg]
                    output = f"complete -C '{script_path}' {cmd_name_arg}"
                else:
                    output = f"complete: {cmd_name_arg}: no completion specification"
                print(output)
            elif len(cmd_parts) > 2 and cmd_parts[1] == "-r":
                cmd_name_arg = cmd_parts[2]
                if cmd_name_arg in COMPLETIONS:
                    del COMPLETIONS[cmd_name_arg]
            elif len(cmd_parts) > 3 and cmd_parts[1] == "-C":
                script_path = cmd_parts[2]
                cmd_name_arg = cmd_parts[3]
                COMPLETIONS[cmd_name_arg] = script_path
        elif cmd_name == "jobs":
            display_jobs()
        elif cmd_name == "exit":
            pass  # Should not be called in pipeline context

        return output
    finally:
        # Restore original file descriptors
        if old_stdin is not None:
            os.dup2(old_stdin, 0)
            os.close(old_stdin)
        if old_stdout is not None:
            os.dup2(old_stdout, 1)
            os.close(old_stdout)
        if old_stderr is not None:
            os.dup2(old_stderr, 2)
            os.close(old_stderr)


def complete(text, state):
    """Tab completion function for builtin commands, PATH executables, filenames, and registered completers."""
    if state == 0:
        matches = []
        line_buffer = readline.get_line_buffer()

        # Check if we're in argument position (after a command + space)
        parts = line_buffer.split()
        in_argument_position = len(parts) > 1 or line_buffer.endswith(" ")

        if in_argument_position and parts:
            # Get the command name (first token)
            cmd_name = parts[0]
            # Check if a completer is registered for this command
            if cmd_name in COMPLETIONS:
                completer_path = COMPLETIONS[cmd_name]
                # Get the word being completed (text)
                word_being_completed = text
                # Get the previous word (empty string if there's no preceding word)
                prev_word = parts[-2] if len(parts) > 1 else ""
                # Set COMP_LINE and COMP_POINT environment variables
                comp_env = os.environ.copy()
                comp_env["COMP_LINE"] = line_buffer
                comp_env["COMP_POINT"] = str(len(line_buffer))
                try:
                    result = subprocess.run(
                        [completer_path, cmd_name, word_being_completed, prev_word],
                        capture_output=True,
                        text=True,
                        timeout=5,
                        env=comp_env
                    )
                    if result.returncode == 0 and result.stdout.strip():
                        # Each line of output is a completion candidate
                        for line in result.stdout.strip().split("\n"):
                            candidate = line.strip()
                            if candidate:
                                matches.append((candidate, False))
                except (subprocess.TimeoutExpired, OSError, PermissionError):
                    pass

        if not matches:
            # Add filename/directory matches (current directory or nested paths)
            if "/" in text:
                # Nested path: split at last "/" to get directory and prefix
                last_slash = text.rfind("/")
                dir_part = text[:last_slash + 1]  # includes the "/"
                prefix = text[last_slash + 1:]
                try:
                    for entry in os.listdir(dir_part):
                        if entry.startswith(prefix):
                            full_path = dir_part + entry
                            is_dir = os.path.isdir(full_path)
                            matches.append((full_path, is_dir))
                except OSError:
                    pass
            else:
                try:
                    for filename in os.listdir("."):
                        if filename.startswith(text):
                            is_dir = os.path.isdir(filename)
                            matches.append((filename, is_dir))
                except OSError:
                    pass
            # Only offer builtin/executable matches in command position
            if not in_argument_position:
                for b in BUILTINS:
                    if b.startswith(text) and b not in [m[0] for m in matches]:
                        matches.append((b, False))
                for directory in os.environ.get("PATH", "").split(os.pathsep):
                    try:
                        for filename in os.listdir(directory):
                            if filename.startswith(text) and os.access(os.path.join(directory, filename), os.X_OK):
                                if filename not in [m[0] for m in matches]:
                                    matches.append((filename, False))
                    except (OSError, PermissionError):
                        continue

        complete.matches = sorted(matches, key=lambda x: x[0])
    if state < len(complete.matches):
        match, is_dir = complete.matches[state]
        # Single match: append "/" for directories, " " for files
        if len(complete.matches) == 1:
            return match + "/" if is_dir else match + " "
        return match
    return None


def display_matches(substitution, matches, longest_match_length):
    """Custom display function for multiple matches."""
    sys.stdout.write("\n")
    # Format each match: directories get trailing "/", files get nothing
    formatted = []
    for m in matches:
        if os.path.isdir(m):
            formatted.append(m + "/")
        else:
            formatted.append(m)
    sys.stdout.write("  ".join(formatted) + "\n")
    sys.stdout.write(f"$ {readline.get_line_buffer()}")
    sys.stdout.flush()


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
    # Set up tab completion
    readline.set_completer(complete)
    readline.parse_and_bind("tab: complete")
    readline.set_completion_display_matches_hook(display_matches)
    # Remove / from completer delimiters so paths are completed as a whole word
    readline.set_completer_delims(" \t\n")

    while True:
        try:
            reap_background_jobs()
            sys.stdout.write("$ ")
            sys.stdout.flush()
            command = input()
            parts = parse_arguments(command)
            if not parts:
                continue

            # Check for background execution (&)
            background = False
            if parts[-1] == "&":
                background = True
                parts = parts[:-1]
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
            elif parts[0] == "complete":
                if len(parts) > 2 and parts[1] == "-p":
                    cmd_name = parts[2]
                    if cmd_name in COMPLETIONS:
                        script_path = COMPLETIONS[cmd_name]
                        output = f"complete -C '{script_path}' {cmd_name}"
                    else:
                        output = f"complete: {cmd_name}: no completion specification"
                    if redirect_file:
                        with open(redirect_file, "a" if append_mode else "w") as f:
                            f.write(output + "\n")
                    else:
                        print(output)
                elif len(parts) > 2 and parts[1] == "-r":
                    cmd_name = parts[2]
                    if cmd_name in COMPLETIONS:
                        del COMPLETIONS[cmd_name]
                elif len(parts) > 3 and parts[1] == "-C":
                    script_path = parts[2]
                    cmd_name = parts[3]
                    COMPLETIONS[cmd_name] = script_path
            elif parts[0] == "jobs":
                display_jobs()
            elif parts[0] == "type":
                output = None
                if len(parts) > 1 and parts[1] in ("echo", "exit", "type", "pwd", "cd", "complete", "jobs"):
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
                # Check for pipeline (|)
                if "|" in parts:
                    pipe_idx = parts.index("|")
                    left_parts = parts[:pipe_idx]
                    right_parts = parts[pipe_idx + 1:]

                    if left_parts and right_parts:
                        # Create a pipe
                        read_fd, write_fd = os.pipe()

                        left_is_builtin = is_builtin(left_parts[0])
                        right_is_builtin = is_builtin(right_parts[0])

                        if left_is_builtin and right_is_builtin:
                            # Both are builtins - handle with file descriptor redirection
                            # Execute left builtin with stdout connected to pipe
                            execute_builtin(left_parts, stdout_fd=write_fd)
                            os.close(write_fd)

                            # Execute right builtin with stdin connected to pipe
                            execute_builtin(right_parts, stdin_fd=read_fd)
                            os.close(read_fd)

                        elif left_is_builtin:
                            # Left is builtin, right is external
                            # Execute left builtin with stdout connected to pipe
                            execute_builtin(left_parts, stdout_fd=write_fd)
                            os.close(write_fd)

                            # Run right command with stdin connected to pipe
                            right_proc = subprocess.Popen(
                                right_parts,
                                stdin=read_fd,
                                stdout=subprocess.PIPE if redirect_file else None,
                                stderr=subprocess.PIPE if stderr_redirect_file else None
                            )
                            os.close(read_fd)

                            # Handle output redirection for the right command
                            if redirect_file:
                                with open(redirect_file, "a" if append_mode else "w") as stdout_f:
                                    stdout_data = right_proc.stdout.read() if right_proc.stdout else b""
                                    stdout_f.write(stdout_data.decode())
                            else:
                                # Let the right command's stdout go to the terminal
                                if right_proc.stdout:
                                    sys.stdout.buffer.write(right_proc.stdout.read())
                                    sys.stdout.buffer.flush()

                            # Handle stderr redirection
                            if stderr_redirect_file:
                                with open(stderr_redirect_file, "a" if stderr_append_mode else "w") as stderr_f:
                                    stderr_data = right_proc.stderr.read() if right_proc.stderr else b""
                                    stderr_f.write(stderr_data.decode())

                            right_proc.wait()

                        elif right_is_builtin:
                            # Left is external, right is builtin
                            # Run left command with stdout connected to pipe
                            left_proc = subprocess.Popen(
                                left_parts,
                                stdout=write_fd,
                                stderr=subprocess.PIPE if stderr_redirect_file else None
                            )
                            os.close(write_fd)

                            # Execute right builtin with stdin connected to pipe
                            execute_builtin(right_parts, stdin_fd=read_fd)
                            os.close(read_fd)

                            # Wait for left process to complete
                            left_proc.wait()

                        else:
                            # Both are external commands
                            left_proc = subprocess.Popen(
                                left_parts,
                                stdout=write_fd,
                                stderr=subprocess.PIPE if stderr_redirect_file else None
                            )
                            os.close(write_fd)

                            right_proc = subprocess.Popen(
                                right_parts,
                                stdin=read_fd,
                                stdout=subprocess.PIPE if redirect_file else None,
                                stderr=subprocess.PIPE if stderr_redirect_file else None
                            )
                            os.close(read_fd)

                            # Handle output redirection for the right command
                            if redirect_file:
                                with open(redirect_file, "a" if append_mode else "w") as stdout_f:
                                    stdout_data = right_proc.stdout.read() if right_proc.stdout else b""
                                    stdout_f.write(stdout_data.decode())
                            else:
                                # Let the right command's stdout go to the terminal
                                if right_proc.stdout:
                                    sys.stdout.buffer.write(right_proc.stdout.read())
                                    sys.stdout.buffer.flush()

                            # Handle stderr redirection
                            if stderr_redirect_file:
                                with open(stderr_redirect_file, "a" if stderr_append_mode else "w") as stderr_f:
                                    stderr_data = right_proc.stderr.read() if right_proc.stderr else b""
                                    stderr_f.write(stderr_data.decode())

                            right_proc.wait()
                            left_proc.wait()
                    else:
                        print("syntax error near unexpected token `|'")
                else:
                    # Single command execution (not a pipeline)
                    executable = find_executable(parts[0])
                    if executable:
                        if background:
                            # Run in background
                            # Assign job number: recycle to 1 if table is empty, otherwise max + 1
                            if BACKGROUND_JOBS:
                                job_number = max(BACKGROUND_JOBS.keys()) + 1
                            else:
                                job_number = 1
                            stdout_f = open(redirect_file, "a" if append_mode else "w") if redirect_file else None
                            stderr_f = open(stderr_redirect_file, "a" if stderr_append_mode else "w") if stderr_redirect_file else None
                            try:
                                proc = subprocess.Popen(parts, stdout=stdout_f, stderr=stderr_f)
                                command_str = " ".join(parts) + " &"
                                BACKGROUND_JOBS[job_number] = {
                                    "process": proc,
                                    "pid": proc.pid,
                                    "command": command_str,
                                    "status": "Running"
                                }
                                print(f"[{job_number}] {proc.pid}")
                            except Exception as e:
                                print(f"{parts[0]}: {e}")
                                if stdout_f:
                                    stdout_f.close()
                                if stderr_f:
                                    stderr_f.close()
                        else:
                            # Run in foreground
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
