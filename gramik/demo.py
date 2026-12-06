"""
Made-up users and a starting rate board for the simulator and the screen recording.
Everyone can both buy and sell (retailers and distributors trade both ways).
"""

# name -> registered district (used when a message doesn't say where)
DEMO_USERS = {
    "Ramesh Khad Bhandar": "Barabanki",
    "Shukla Agro Agency": "Lucknow",
    "Yadav Krishi Kendra": "Lucknow",
    "Maurya Traders": "Raebareli",
    "Verma Beej Bhandar": "Sitapur",
    "Gupta Fertilizers": "Unnao",
    "Anil Kumar": "Lucknow",
    "Mohan Lal Kisan Store": "Ayodhya",
    "Imran Traders": "Hardoi",
}

# Listings already on the board when the demo starts.
# Ramesh has none: the recording starts with him posting live.
SEED_LISTINGS = [
    ("Shukla Agro Agency", "DAP", "Lucknow", 1330, 80),
    ("Yadav Krishi Kendra", "DAP", "Lucknow", 1345, 120),
    ("Maurya Traders", "DAP", "Raebareli", 1340, 60),
    ("Yadav Krishi Kendra", "UREA", "Lucknow", 265, 150),
    ("Verma Beej Bhandar", "UREA", "Sitapur", 270, 500),
    ("Gupta Fertilizers", "UREA", "Unnao", 268, 200),
]


def seed(board):
    for vendor, product, district, price, stock in SEED_LISTINGS:
        board.post_listing(vendor, product, district, price, stock)
    return board
