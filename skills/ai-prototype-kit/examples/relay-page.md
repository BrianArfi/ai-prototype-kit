---
type: page
title: Relay pilot
brand: Relay
author: Operations
date: 22 December
---
# Open issues get lost between shifts | Relay turns a 90 second spoken handover into a list with owners and deadlines.
@hero
ask: Approve a four week pilot at Site 4 and Site 9 today. It costs $48 a month.
button: See the decision -> #decision
- 61 | open issues missed in October | tone=bad source="Operations team"
- 9 | of them stopped a loading dock, about $1,800 each | tone=bad source="Operations team"
- 25 min | to find out what is still open, each handover | source="Operations team"

# The handover is a voice note and a sheet of paper
nav: Today
@text
We run **14 warehouses**, 3 shifts a day, **42 handovers a day**. The outgoing lead records a WhatsApp voice note and fills in a paper sheet. The incoming lead listens, reads and asks around.

On 12 October the night shift at Site 4 counted **1,100 pallets again**, because the note about a damaged rack was not passed on.

# Ninety seconds of talking becomes a list
nav: How it works
@flow
- Talk | the outgoing lead speaks for 90 seconds | icon=mic
- List | each open issue gets an owner and a deadline | icon=list-checks
- Confirm | the incoming lead taps each issue on a phone | icon=check tone=good

# A two week test cut reading time and misses
nav: Test result
source: Test at Site 4, two weeks, 84 handovers
@stats
- Reading time | per handover | from="25 min" to="6 min" good=down
- Missed issues | per week, Site 4 | from=7 to=1 good=down

# What changes for a site lead
nav: A shift change
@before-after
- Listen to a voice note
- Read a paper sheet
- Ask who owns each problem
+ Read one list
+ See the owner and deadline of each issue
+ Confirm on the phone

# Relay costs less than a task app and gets used
nav: Options
@compare
columns: Keep paper | Task app | Relay
pick: Relay
- Price per user | Free | $9 | $4
- On the floor | 61 misses a month | Nobody fills it in | Tested at Site 4
- New hardware | no | no | no

# Some things work today, one does not yet
nav: What is built
@board
columns: Works today | Not built yet
- Voice to list | Works today | tone=good
- Confirm on a phone | Works today | tone=good
- Daily summary | Works today | tone=good
- Link to the maintenance system | Not built yet | Issues are not copied there | tone=warn

# The pilot runs four weeks in two sites
nav: Pilot plan
@plan
from: 2027-01-04
unit: week
- Set up the phones | 2027-01-04..2027-01-05 | Marcus
- 12 leads use Relay | 2027-01-06..2027-02-02 | Site 4 and Site 9
- Review the two targets | 2027-02-02 | go or stop | tone=accent

# Two numbers decide if it goes further
nav: Success
@table
columns: Measure | Today | Target
- Missed issues per site per week | 7 at Site 4 before the test | below 2
- Handovers confirmed inside 10 minutes | not measured | 80%

# Three people carry it
nav: People
@people
- Dewi | operations, owns the pilot
- Marcus | IT, sets up the phones
- Lena | site lead at Site 9, joins after training

# Questions you may have
nav: Questions
@faq
- Do we need new phones? | No. Relay runs on the phones people already have.
- Is the audio kept? | No. It is deleted after 24 hours.
- What does it cost? | $4 per user a month. 12 leads is $48 a month.

# Decision
@decision
recommend: Run the pilot at Site 4 and Site 9 from 6 January to 2 February
why: In the Site 4 test, missed issues fell from 7 to 1 a week
owner: Dewi
date: today
question: Is there a reason not to approve the pilot today?
