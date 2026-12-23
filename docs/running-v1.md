# Running v1

`main` is the new gateway. v1, the previous one, is the
[v1.0.0](https://github.com/HammerMei/agentcoop/releases/tag/v1.0.0) release and is not
developed any more. Its README, install guide and user guide are in that tag, which you can
browse at [`tree/v1.0.0`](https://github.com/HammerMei/agentcoop/tree/v1.0.0).

## Install v1

Clone the tag and run the script that is in it:

```bash
git clone --branch v1.0.0 https://github.com/HammerMei/agentcoop.git
cd agentcoop && bash install.sh
```

`coop` runs from the directory you cloned, so keep it.

**Do not use the `curl … /main/install.sh | bash` line** that the v1.0.0 README,
`INSTALL.md` and user guide show. It downloads `install.sh` from `main` and, run through a
pipe, clones the default branch. That installs the new gateway, not v1.

The script ends by saying the repository was cloned to `~/.agentcoop/repo`. That is its
wording for the pipe case; with a local run the repository is the directory you ran it
from, and `~/.agentcoop/install_meta.json` records it.

## Upgrade

v1.0.0 is the last v1 release, so there is nothing newer to upgrade to. `coop upgrade`
runs `git pull` in the clone, which has no branch checked out at a tag, so it stops with
an error and leaves the install as it is.

## One install per account

v1 and the new gateway both install a `coop` command and both keep their files in
`~/.agentcoop`, with configuration in different formats. Install one of them per account.
