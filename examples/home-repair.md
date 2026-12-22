---
type: mockup
title: Fixwell home repair
device: phone
style: typographic
---
# Book | What is broken
bar: What needs fixing? | 18 Alder Lane
grid: | cols=2
- Plumbing | from $40 | icon=wrench -> pick-a-time
- Electric | from $45 | icon=zap -> pick-a-time
- Heating | from $60 | icon=sun -> pick-a-time
- Locks | from $35 | icon=lock -> pick-a-time
field: Tell us more | | placeholder="Kitchen tap drips all night" | multiline
button: Choose a time -> pick-a-time
> Say: four tiles cover most calls.

# Pick a time | Sami, plumber
bar: When should Sami come? | Plumbing, about 1 hour | back
calendar: 2027-03 | pick=12 | off=sun
chips: 09:00 | 11:00* | 14:00 | 16:30
button: Book Friday visit -> on-the-way
button: No time works | secondary -> no-times

# On the way | Live status
bar: Sami is on the way | Arrives in about 9 minutes | back
map: Sami's van | 2.1 km
- Workshop
- 18 Alder Lane
timeline: Your repair
- Booked | Friday, 11:00 | done
- On the way | 9 minutes away | now
- Work done | Not yet
button: The work is done -> pay

# Pay | After the visit
bar: Pay for the repair | Tap fixed, 45 minutes | back
receipt: Visit 318 | total=$64.00 | note=No charge until you approve
- Call-out | $25.00
- Labour, 45 minutes | $30.00
- Tap cartridge | $9.00
button: Pay $64.00 -> rate set paid=1

# Rate | Thank you
bar: How did Sami do? | Paid $64.00
rating: Your visit | 4
chips: On time* | Clean | Fair price
field: Anything else? | | placeholder="Optional" | multiline
button: Send rating -> toast:Thank you, Sami sees this today
button: Book another repair | secondary -> book

# No times | Fully booked
bar: No free time | Plumbing this week | back
empty: No plumber is free this week | We can tell you when a time opens up | icon=calendar
button: Tell me when -> toast:We will send a message
button: Pick another week | secondary -> back
