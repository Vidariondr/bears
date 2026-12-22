# 04: Reorder the rows by drag and drop

**What's wanted:** in the Discovery home's **Edit rows** panel, reorder the rows by dragging them
instead of the up/down arrow buttons.

**Blocked by:** None

**Category:** enhancement

**Status:** needs-triage

## Found at /manual-test

Commit tested: `24496dd`. Case "Edit rows":

> On the Discovery home, press **Edit rows**. Move **Weekly Jams** to the top with its up button,
> press **Hide** on **Weekly Exploration**, then **Done**. [...]

Result: feels wrong (everything worked as expected). The user's note:

> it'd be better to have as drag and drop instead of arrows

Open questions for triage: keep the arrows next to the drag handle for keyboard and screen
readers? Touch dragging at phone width?
