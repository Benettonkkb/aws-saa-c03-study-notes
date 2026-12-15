# AWS Quiz Capstone

This project is a quiz app for AWS certification practice. The team can review the code and run project checks on a laptop. The presenter hosts the live demo in a personal AWS account.

## Start here

Install **Git for Windows** and **Python 3.12**. Open **Git Bash** in the folder where you want to keep the project. Run each command separately and wait for it to finish before moving on.

**1. Clone the repository**

```bash
git clone -b capstone/github-cicd https://github.com/fgump2065/aws-saa-c03-study-notes.git
```

**2. Open the capstone folder**

```bash
cd aws-saa-c03-study-notes/npower-capstone
```

**3. Set up Python**

```bash
bash capstone.sh prepare
```

This creates a local Python environment and installs the project dependencies. Package installation requires internet access. Commands that need Python can also do this automatically on first use.

**4. Run the project checks**

```bash
bash capstone.sh check
```

The checks validate the quiz bank and CloudFormation templates and test both APIs with simulated data. These steps need no AWS credentials or Docker. To try the full quiz in a browser, use the demo URL shared by the presenter.

## Find your way around

| Folder | What is inside |
| --- | --- |
| `frontend/` | Quiz screens, styles, and browser code |
| `questions-api/` | API that loads quiz questions |
| `scoring-api/` | API that checks submitted answers |
| `data/` | Quiz question bank |
| `docs/` | Architecture diagram and demo checklist |
| `infrastructure/cloudformation/` | AWS templates, pipeline, and deployment tools |

From this folder, use `bash capstone.sh --help` to see the available commands. The [personal AWS deployment guide](infrastructure/cloudformation/README.md) is for the presenter. The [demo checklist](docs/demo-checklist.md) lists what to verify before, during, and after the presentation.
