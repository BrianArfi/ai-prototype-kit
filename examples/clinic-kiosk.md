---
type: mockup
title: Willow Street Clinic check-in
device: kiosk
style: typographic
---
# Welcome | Kiosk at the front door
bar: Welcome to Willow Street Clinic | Check in for your visit
heading: Check in here | It takes about one minute. | icon=user
button: I have an appointment -> your-birthday
button: I need help | secondary -> ask-the-desk
> Say: one choice for almost everyone, one way out for the rest.

# Your birthday
bar: When were you born? | | back
field: Day, month, year | 04 / 11 / 1987 | placeholder="DD / MM / YYYY"
button: Find my visit -> your-visit
button: Demo: a date with no visit | text -> not-found

# Your visit
bar: Is this your visit? | | back
card: 10:20 with Dr. Imani Sato | Room 4, first floor
- Name | Jo M.
- Visit | Yearly check-up
button: Yes, check me in -> done set here=1
button: No, this is not mine | secondary -> ask-the-desk

# Done | Queue number
bar: You are checked in | Take a seat on the first floor
stats:
- B 27 | your number
- 12 min | about to wait
banner: Dr. Sato is running on time | Watch the screen for B 27 | tone=good
button: Print my number -> toast:Printing B 27
button: Finish | secondary -> welcome

# Not found
bar: No visit found | | back
empty: Nothing booked for 04 / 11 / 1987 today | Check the date, or ask at the desk | icon=calendar
button: Type the date again -> your-birthday
button: Ask at the desk | secondary -> ask-the-desk

# Ask the desk
bar: Please go to the desk | It is to your left, past the plants | back
heading: Say the kiosk sent you | Someone will help you check in. | icon=users
button: Start over -> welcome
