---
type: mockup
title: Maple Crumb, order desk
device: desktop
style: typographic
---
# Today | Friday 12 March, 06:40
bar: Today's orders | Maple Crumb bakery, pickup and delivery | icon=bell -> toast:No new alerts
stats:
- 18 | orders today
- 5 | due before 09:00 | tone=warn
- $642 | booked today
- 1 | item running out | tone=bad
banner: Rye flour is running out | 4 kg left, today's orders need 6 kg | tone=bad -> stock
table: Due next | Order | Customer | Due | Total | State
- #1042 | Harbor Cafe | 07:30 | $86.00 | tag=Baking tone=warn -> order-1042
- #1043 | Nadia Okonkwo | 08:00 | $24.50 | tag=Ready tone=good -> order-1042
- #1044 | Corner Deli | 08:30 | $132.00 | tag=Waiting -> order-1042
- #1045 | Tom Verhey | 09:00 | $18.00 | tag=Waiting -> order-1042
buttons: New order -> new-order | Check stock -> stock
nav: Orders* | Stock icon=package -> stock | Customers icon=users -> customers
> Say: the baker sees what is due next without opening anything.

# Order 1042 | Harbor Cafe, due 07:30
bar: Order #1042 | Harbor Cafe, pickup at 07:30 | back
cols: 2 | ratio=3:2
receipt: Items | total=$86.00 | note=Invoice, paid at month end
- 8x Sourdough loaf | $56.00
- 12x Cinnamon bun | $30.00
cols: next
timeline: Progress
- Ordered | Yesterday, by phone | done | meta=16:12
- In the oven | Sourdough, batch 2 of 3 | now
- Ready for pickup | Shelf B
text: Note from the cafe: slice two of the loaves. | tone=muted
cols: 1
buttons: Mark as ready* -> toast:Harbor Cafe gets a message | Report a problem -> dialog:Problem
nav: Orders* -> today | Stock icon=package -> stock | Customers icon=users -> customers

# Stock | What today's orders need
bar: Stock | Counted at 05:00 | back
cols: 2 | ratio=3:2
table: Ingredients | Item | In stock | Needed today | State
- Rye flour | 4 kg | 6 kg | tag=Short tone=bad -> reorder
- Butter | 7 kg | 5 kg | tag=Low tone=warn -> reorder
- Wheat flour | 52 kg | 31 kg | tag=Fine tone=good
- Eggs | 180 | 96 | tag=Fine tone=good
cols: next
chart: Rye flour used | unit=kg
- Mon | 5
- Tue | 4
- Wed | 7
- Thu | 6
cols: 1
button: Order from the mill -> reorder
nav: Orders -> today | Stock* icon=package | Customers icon=users -> customers
> Say: the shortage shows before the first rye loaf is promised twice.

# Reorder | Hillside Mill
bar: Order flour | Hillside Mill delivers Monday and Thursday | back
banner: Monday is too late for today | Borrow 2 kg from the second shop, or take rye off the menu after order #1048 | tone=warn
select: Ingredient | Rye flour, 25 kg sack
- Rye flour, 25 kg sack
- Butter, 10 kg box
stepper: Sacks | 2 | min=1 | max=10
field: Note for the mill | | placeholder="Back door before 07:00"
buttons: Send the order* -> toast:Order sent to Hillside Mill | Cancel -> back
nav: Orders -> today | Stock* icon=package -> stock | Customers icon=users -> customers

# New order | Phone or counter
bar: New order | | back
cols: 2
field: Customer | | placeholder="Name or phone number"
select: Pickup time | 09:00
- 09:00
- 11:00
- 15:00
cols: next
stepper: Sourdough loaf | 2 | min=0 | max=40
stepper: Rye loaf | 0 | min=0 | max=4
stepper: Cinnamon bun | 6 | min=0 | max=60
cols: 1
text: Rye is limited to 4 loaves today. | tone=muted
button: Save order -> toast:Order #1046 saved
nav: Orders* -> today | Stock icon=package -> stock | Customers icon=users -> customers

# Customers
bar: Customers | Regulars with a standing order | back
search: Find a customer
empty: No customer picked | Search by name or phone number to see past orders | icon=user action="New order" -> new-order
nav: Orders -> today | Stock icon=package -> stock | Customers* icon=users

# dialog:Problem | What is wrong with #1042?
radio: Pick one
- Will be late*
- Not enough of an item
- Customer changed the order
buttons: Tell the cafe* -> toast:Message sent | Close -> back
