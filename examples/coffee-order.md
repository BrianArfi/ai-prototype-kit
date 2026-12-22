---
type: mockup
title: Brewline
device: phone
style: typographic
---
# Menu | order ahead
bar: Order ahead
text: Harbour Street · Open until 18:00 · 4 min walk
list:
- Oat latte | Double shot, steamed oat milk | icon=coffee meta=$4.50 -> customise
- Flat white | Ristretto, whole milk | icon=coffee meta=$4.20 -> customise
- Cold brew | Steeped 18 hours | icon=cup-soda meta=$3.90 -> customise
> Three drinks, one tap to order. No sign-in in the way.

# Customise
bar: Oat latte | back
image: | Oat latte | icon=coffee
chips: Small | Medium* | Large
chips: Oat* | Whole | Almond
toggle: Extra shot | +$0.80
button: Add to order · $4.50 -> checkout
> The defaults are already picked, so most people tap once.

# Checkout
bar: Checkout | back
receipt: Your order | total=$4.50
- Oat latte, Medium | $4.50
- Service fee | $0.00 | extra
radio: Pick up
- As soon as possible*
- In 15 min
- In 30 min
card: Pay with
- Card | ending 4242
button: Pay $4.50 -> order-status
> Price and pick-up time on one screen.

# Order status
bar: Your order
banner: Ready in about 4 minutes | Show this code at the pick-up shelf | tone=good
stats:
- B-217 | pick-up code
timeline:
- Order received | | done
- Barista is making it | | now
- Ready on the shelf |
button: Order something else -> menu
> The code is large enough to read across the counter.
