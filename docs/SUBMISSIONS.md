# Submitting designs to be official Habit Hero art

Designs saved in the Workshop are **private to your game** by default. They
stay in your Habit Hero database and are never sent anywhere.

If you want to contribute a design as an official resource, you can submit it
for review. Official submissions are licensed under
[CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/): everyone can use
and adapt them, and the artist gets credit. You need a free GitHub account.

## How to submit

1. In the Workshop, save your gear, character or furniture design.
2. Click **Submit as official** on its tile, enter the credit name you want
   shown (and a link, if you like), and agree to the license.
3. The app opens the **Design submission** form on GitHub with your design
   already filled in. Press **Create**.
   - Very large designs don't fit in a link. Then the app copies the design
     instead: paste it into the **Design JSON** box before pressing Create.
   - If the device won't allow copying, the design is saved as a file to
     attach to the form.
4. An automatic check runs within a minute or two and comments on the issue.
   If it finds a problem (a name that's already taken, a box not ticked), edit
   the issue to fix it and the check runs again.

A **remix** of an official design carries a credit to the original ("Remix of
Wizard Hat by Habit Hero"), and the submission includes it.

If a submission is not accepted, or while it is waiting, your private copy
stays in your own game and is unaffected. You can keep using it there.

## Reviewing a submission (Brandon)

Submissions are GitHub issues with the `design-submission` label:
<https://github.com/librarykaiju/habit-hero/issues?q=is%3Aissue+is%3Aopen+label%3Adesign-submission>

Wait for the automatic check's ✅ comment (a ❌ adds the `needs-fix` label).
Then look at the design itself: paste its JSON into a test game's Workshop,
or read the pixels in the issue. Approve only if all of these hold:

- [ ] **Right for kids.** Nothing violent beyond cartoon gear, nothing scary,
      rude, suggestive or hateful, and no hidden words or symbols in the pixels.
- [ ] **Original.** Not traced or copied from another game, brand or artist
      (no logos, no recognisable characters). When unsure, ask in the issue.
- [ ] **Reads well** at the size it's shown: the shape is recognisable, it
      suits its slot, and it doesn't clash with the Garden palette.
- [ ] **Not a near-duplicate** of a starter or official design under another
      name. The check only catches exact name matches.
- [ ] **Credit is fine to show publicly:** no full names of children, no
      email addresses or personal details. The link, if any, is a profile or
      website, not a tracking or shopping link.
- [ ] **Both license boxes are ticked** (the check enforces this).

To approve, add the **`approved`** label. A GitHub Action adds the design to
the newest `official_art/community-NN.json` pack (a new pack every 25
designs), runs the tests, and opens a pull request that closes the issue.
Merge it, deploy, and game masters get it with **Add starter pack**. Only the
repository owner's label starts the Action.

**Your own designs** skip that step. When the repository owner's GitHub
account opens the submission, the Action adds it and merges the pull request
right away, as long as the check passes. It goes by the GitHub account, not the
credit name, so nobody else can get approved by typing "B. John". The app
remembers the last credit name and link you used on each device.

To turn one down, comment with the reason and close the issue as "not
planned". To ask for changes, comment; the submitter edits the issue and the
check runs again.

By hand (same result as the Action):

```
python tools/submissions.py check issue-body.md
python tools/submissions.py add issue-body.md --issue 12
```

## How approved designs reach games

The app loads approved packs from `official_art/*.json` when a game master
clicks **Add starter pack** in Game master settings. Existing names are
skipped, so clicking it again after new packs are deployed adds only the new
official designs. Official designs are shown under **Official designs** with
their artist credit and cannot be edited or deleted in the Workshop.
