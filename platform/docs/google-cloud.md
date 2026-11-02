# Google Cloud: the project and the work machine

**The oilfield water work uses none of this** (round 3, 2026-10-30): its bulk pulls run in Claude Code on Ethan's own computer and its refreshes as GitHub Actions (`platform/docs/oilfield-water.md`). The rest of this page is as it was.

Google Cloud gives the program a machine that does not disappear between sessions: its disk keeps the county files
and the index, it can run the long jobs, and Claude sessions can work on it through Remote Control. Nothing here is a
secret; credentials never enter the repository.

## The project

- Project: `project-0728ddf5-e4ee-4fe8-bea`, inside an organization whose default ("secure by default") policies apply.
- Set up by Ethan in Cloud Shell on 2026-10-28: the Compute Engine, Cloud Storage and IAM APIs enabled; a service
  account `acre-claude@project-0728ddf5-e4ee-4fe8-bea.iam.gserviceaccount.com` with Compute Instance Admin (v1),
  Service Account User and Storage Admin on the project.
- **No key file.** Creating a key for that account was refused by the organization policy
  `constraints/iam.disableServiceAccountKeyCreation`. That policy stays: the account is used as the work machine's own
  identity instead, which Google Cloud hands to programs on the machine without any key (`gcloud` and `gsutil` there
  just work).

## The work machine (`acre-work`)

Created from Cloud Shell:

```bash
P=project-0728ddf5-e4ee-4fe8-bea
gcloud compute instances create acre-work --project=$P --zone=us-central1-a \
  --machine-type=e2-standard-4 --boot-disk-size=200GB --boot-disk-type=pd-balanced \
  --image-family=ubuntu-2404-lts-amd64 --image-project=ubuntu-os-cloud \
  --service-account=acre-claude@$P.iam.gserviceaccount.com --scopes=cloud-platform
```

If the project has no `default` network (some organizations skip creating it):
`gcloud compute networks create default --subnet-mode=auto` and
`gcloud compute firewall-rules create default-allow-ssh --network=default --allow=tcp:22`, then create the machine.

Then, in the machine's browser SSH window (Compute Engine → VM instances → acre-work → SSH):

```bash
sudo apt-get update -qq && sudo apt-get install -y -qq gh
gh auth login          # GitHub.com, HTTPS, log in with a web browser: enter the code it shows at github.com/login/device
gh repo clone esserethan3/Acre-AI -- --branch claude/real-estate-scoring-platform-ncahlg
bash ~/Acre-AI/deploy/workbox_setup.sh
source ~/.bashrc; cd ~/Acre-AI && claude                # sign in to Claude, then /exit
tmux new -s claude -c ~/Acre-AI 'claude remote-control'  # Ctrl-b then d leaves it running
```

`deploy/workbox_setup.sh` installs the system packages, Google Chrome, a Python environment with the repository's pins
(`~/acre-venv`) and Claude Code, and checks every module compiles. A Claude session then asks to use the folder
`Acre-AI` on `acre-work`; Ethan approves each request in the Claude app. After the machine restarts, the tmux line is
run again.

**Cost** (on-demand, us-central1, approximate): e2-standard-4 about $0.13 an hour (about $100 a month left running) and
the 200 GB balanced disk about $20 a month whether the machine runs or not. Stop it when idle:
`gcloud compute instances stop acre-work --zone=us-central1-a` (start it the same way). A bigger machine for a heavy
job: stop, `gcloud compute instances set-machine-type acre-work --zone=us-central1-a --machine-type=e2-standard-16`,
start.

## What it is for, in order

1. **A persistent home for `cad_local/`** (county files, the statewide index, ledgers): a session container is wiped
   when it is reclaimed; this disk is not.
2. **The long jobs**: the intake passes still to run on about 108 counties after the parcel repair, index rebuilds,
   the tax-roll and delinquency refreshes, a clerk drive's import when one arrives.
3. **CI again** (dropped 2026-10-30, oilfield round 3: CI runs on GitHub's runners within Ethan's Actions budget, and `tests.yml` no longer reads a runner variable): a GitHub self-hosted runner on this machine runs the `tests` workflow without GitHub-hosted minutes
   (the repository is private, which is what makes a self-hosted runner safe). Registration is GitHub's own page
   (Settings → Actions → Runners → New self-hosted runner, Linux x64: paste its commands in the SSH window, then
   `sudo ./svc.sh install && sudo ./svc.sh start`); the workflow's `runs-on` then changes to `self-hosted`.
4. **Backups** to a Cloud Storage bucket in the project.
5. Later, **the portal** (`platform/docs/deploy.md`), once hosting is decided.

Standing rules apply on this machine as anywhere: the Martin archive work stays paused (`gcp_startup.sh` is the
Martin run's script and is not used here); nothing is sent, bought or published without Ethan; licensed and private
data stays in `cad_local/`, never in git.
