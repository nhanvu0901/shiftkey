# ShiftCheck demo script

Target length: about 2 minutes 40 seconds, spoken at a relaxed pace. Everything on screen is fictional sample data.

## Script

**0:00 - Intro (screen: README top, or the live app's title)**

"Hi, I'm Nhan. This is ShiftCheck, a small app I built for a persona called Chloe Nguyen. Chloe is a second-year nursing student, a competitive swimmer, and she works part time as a cashier at Harbour Foods.

Her problem is simple. Shift changes, bus times and school deadlines all land on the same phone, mixed in with personal messages. If she misses one, a shift can end up on top of a swim meet or a lab, and she finds out too late."

**0:25 - Open the live app (screen: shiftcheck-nhan.azurewebsites.net)**

"This is the live app, running on Azure. It opens with sample data already loaded. Everything here is fictional."

**0:35 - Notifications and Calendar (click Notifications, then Calendar)**

"The Notifications tab shows twelve messages. There are shift swaps that were declined, a message from the swim coach, a notice from the placement office, and some personal ones that have nothing to do with work.

The Calendar tab shows her week: work shifts, swimming and school, in one place."

**1:00 - Analyze (click Analyze notifications)**

"Now I select Analyze notifications. On a fresh run this takes about three to four minutes, because it makes real AI calls on free models. I ran it once before recording, so the result comes back right away."

**1:15 - Results walkthrough (Results tab)**

"Here are the results. At the top is a summary. The app read each message and found three confirmed changes: one shift that someone else now covers, one that was moved to the evening, and one new shift that was added. Requests, declined swaps and personal messages were ignored.

Those changes were applied to a copy of the calendar that only lives in memory. Then plain Python looked for clashes, with a thirty-minute travel buffer. In the raw calendar there are five high-priority clashes. After the updates, three upcoming ones remain. A clash with a required commitment is high priority. A clash with only an optional one, like a study group, is low.

Below that is the message to Dana, Chloe's manager. It asks about only the three shifts that still clash, and it doesn't ask about the shifts that were already covered or moved."

**2:00 - Edit, Check, Copy (edit the message, click Check edited message, then Copy message)**

"Chloe can edit the message. Here I'll change a line, then select Check edited message. The app first checks the dates and times in Python, then an AI model checks the wording. If I add a shift that isn't a real clash, it tells me.

When she's happy with it, she selects Copy message and sends it herself."

**2:25 - Close (screen: Results, or the README)**

"What ShiftCheck doesn't do matters as much. It never sends a message and it never changes a real calendar. The AI can be wrong, so Chloe reviews everything.

What it does do is give her one place to see which shifts clash, before the day arrives, with a draft she can use. The code, the report and this script are on GitHub. Thanks for watching."

## Recording checklist

- [ ] Run Analyze once on the live app before recording so the cached result appears quickly. If it is still slow, cut the wait in editing.
- [ ] Open the live app in a clean browser window at about 1400 px wide, with notifications and extensions hidden.
- [ ] Choose Sample data. Do not upload any real data.
- [ ] Rehearse the edit step: decide in advance what line to change, and check that Check edited message returns a result.
- [ ] Zoom the browser so text is readable at 720p or higher.
- [ ] Do not show the Connection panel in the sidebar or any `.env` file.
- [ ] Record in one take if possible, then trim. Check the final length is under 3 minutes.
- [ ] Upload the video, then replace `DEMO_VIDEO_URL` in `README.md` with the link.
