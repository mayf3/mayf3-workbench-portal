# Workbench Portal

[中文](README.md) · [Skill](skills/workbench-portal/SKILL.md) · [Hybrid integration](docs/hybrid.md) · [MIT](LICENSE)

Find who owns a task, what they deliver, who picks it up, and how to check the handoff. People use a local web directory. Agents read the same catalog, check for existing owners and register a new board only when it has a distinct output.

## Try it

On macOS or Linux with Python 3.10+, [download a release](https://github.com/mayf3/mayf3-workbench-portal/releases/latest) or run the following. The portal has no required third-party packages.

```sh
git clone https://github.com/mayf3/mayf3-workbench-portal.git
cd mayf3-workbench-portal
python3 portal.py --workspace ./workspace init --demo
python3 portal.py --workspace ./workspace serve
```

Open [localhost](http://127.0.0.1:8765), switch the interface to English, press `/` and search for `editor`. Field Notes is a fictional bilingual newsroom. The original catalog text is preserved in both languages. Stop with Ctrl+C. Use `serve --port 0` to choose a free port. Skip `init` on future runs.

In another terminal, from the checkout, run the following.

```sh
export WORKBENCH_PORTAL_INDEX="$PWD/workspace/WORKBENCHES.md"
python3 portal.py find "editor"
python3 portal.py show draft
python3 portal.py plan examples/reuse.json
python3 portal.py plan examples/new.json
```

The first plan recommends `reuse` because `draft` owns writing. The second proposes a prepress board. Inspect alternatives and pending candidates. Proceed only if the status is `compare`, action is `create`, and the new output is independently needed. Copy the second plan's `review` value into the command below. Changing the catalog or request invalidates that plan.

```sh
python3 portal.py create examples/new.json --review 'REPLACE_WITH_REVIEW' --why 'Page dimensions and fonts require an independent print proof.'
python3 portal.py show proof
python3 portal.py audit
python3 portal.py plan examples/new.json
python3 portal.py verify examples/receipt.json
```

Refresh the viewer. Expect five boards and six uniquely owned responsibilities. Replanning returns `reuse`. The last command checks a sample handoff from `draft` to `publish-demo` against a local file. `verified` means the records and bytes match. Confirm authorship and actual business acceptance separately.

## Set up your team

```sh
W="$HOME/my-workbenches"
python3 portal.py --workspace "$W" init
export WORKBENCH_PORTAL_INDEX="$W/WORKBENCHES.md"
python3 portal.py audit
```

- Start with a new empty directory. Edit a private copy of [this request](examples/reuse.json) for the first board. Set `handoffs` to an empty array until receivers exist. Plan, review, create, read back and audit as above. Local creation writes a manifest and README. [Hybrid](docs/hybrid.md) optionally generates a project definition using the upstream CLI. Hosting and workflow execution are separate.
- Tell your agent to read the generated `WORKBENCHES.md` and [Skill](skills/workbench-portal/SKILL.md). You can link the skill into a compatible client's skills directory. Keep real catalogs, credentials, receipts and private links outside source control.
- Maintain `required` in your private `catalog.json`. Zero owners indicates a gap, multiple owners indicate overlap. Check periodically with `audit --every 3600` while the process runs. Audits can only cover declared responsibilities and direct project directories in `boards/`. Review new needs with the team.
- For an existing `boards/<id>/workbench.manifest.json`, plan a matching board-only request without `spec`. If the action is `adopt`, use `adopt` instead of `create` with the reviewed digest and a reason of at least ten characters. This preserves existing files. After an interruption, check `show` and `audit` first.
- The viewer binds to loopback and exposes the catalog to local processes through `/api/registry` and `/api/portal`. Do not expose this unauthenticated local service to the internet.

[Contributing and tests](CONTRIBUTING.md) · [License](LICENSE). The MIT license applies to this repository. Refer to the upstream repository for its own terms.
