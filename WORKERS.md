# Optional agent bridge

GENESIS Studio includes an optional bridge for coding-agent CLIs. It is separate from the Studio UI and is not required to run the application.

The bridge can start a task with selected input files in a separate work directory, inspect the resulting files, and apply reviewed changes. It does not automatically publish changes. Provider CLIs and accounts must be installed and configured by the user.

Before starting a task, select only the files needed for it. A configured provider may receive the task description and selected file contents. Review generated changes and run tests before applying them to a project.

For command examples, run `python -B workers.py --help` from the project directory.
