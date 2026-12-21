# Submitting designs to be official Habit Hero art

Designs saved in the Workshop are **private to your game** by default. They
stay in your Habit Hero database and are never sent anywhere.

If you want to contribute a design as an official resource, you can submit it
for review. Official submissions are licensed under
[CC-BY 4.0](https://creativecommons.org/licenses/by/4.0/): everyone can use
and adapt them, and the artist gets credit.

## How to submit

1. In the Workshop, save your gear, character or furniture design.
2. Click **Submit as official** on its tile. Enter the credit name you want
   shown and download the small JSON file.
3. Open a **Design submission** issue on GitHub:
   <https://github.com/librarykaiju/habit-hero/issues/new?template=design-submission.yml>
4. Paste the JSON into the Design JSON box (or attach the file to the issue).
   Confirm that it is your own work or that you have permission to share it,
   and that you license it under CC-BY 4.0.
5. Brandon reviews the issue. Approved designs are added to an official pack
   file under `official_art/`, with the artist credit and license, and are
   released with the next deploy.

If a submission is not accepted, or while it is waiting, your private copy
stays in your own game and is unaffected. You can keep using it there.

## How approved designs reach games

The app loads approved packs from `official_art/*.json` when a game master
clicks **Add starter pack** in Game master settings. Existing names are
skipped, so clicking it again after new packs are deployed adds only the new
official designs. Official designs are shown under **Official designs** with
their artist credit and cannot be edited or deleted in the Workshop.
