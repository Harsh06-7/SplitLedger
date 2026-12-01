from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeRule:
    key: str
    keywords: tuple[str, ...]
    label: str
    icon: str
    theme_class: str
    tagline: str
    suggestions: list[dict]


THEME_RULES: list[ThemeRule] = [
    ThemeRule(
        key='beach',
        keywords=('goa', 'beach', 'bali', 'maldives', 'gokarna', 'pondicherry', 'andaman', 'phuket', 'coast', 'island'),
        label='Beach & Coastal Vibe',
        icon='bi-brightness-high-fill',
        theme_class='theme-beach',
        tagline='Sun, waves, scooter rentals & beach shack splits.',
        suggestions=[
            {
                'title': 'Book beachside stay & split advance deposit',
                'category': 'Budget Tip',
                'detail': 'Lock in North/South stays early and log the booking deposit as an Equal or Exact split.',
            },
            {
                'title': 'Rent scooters/cars together (keep fuel receipts)',
                'category': 'Activity',
                'detail': 'Pool fuel & rental deposits in one shared expense rather than tiny per-ride transfers.',
            },
            {
                'title': 'Plan sunset shack dinner & water sports',
                'category': 'Activity',
                'detail': 'Compare parasailing/kayaking group packages for discounts.',
            },
            {
                'title': 'Pack SPF 50+ sunscreen, sunglasses & waterproof pouch',
                'category': 'Packing',
                'detail': 'Essential for beach days and boat trips.',
            },
            {
                'title': 'Carry small cash for beach shacks & parking',
                'category': 'Budget Tip',
                'detail': 'Network can be spotty near the shore; keep UPI + backup cash.',
            },
        ],
    ),
    ThemeRule(
        key='mountain',
        keywords=('manali', 'ladakh', 'shimla', 'kasol', 'spiti', 'ooty', 'munnar', 'mountain', 'hill', 'trek', 'snow', 'himalaya'),
        label='Alpine & Mountain Vibe',
        icon='bi-snow2',
        theme_class='theme-mountain',
        tagline='Crisp peaks, homestays, permits & bonfire nights.',
        suggestions=[
            {
                'title': 'Book mountain homestay / heated rooms',
                'category': 'Budget Tip',
                'detail': 'Confirm heater charges upfront and split accommodation equally.',
            },
            {
                'title': 'Arrange local cab / permits for high-altitude passes',
                'category': 'Activity',
                'detail': 'Check weather advisories and split shared cab fares.',
            },
            {
                'title': 'Pack thermal layers, trekking shoes & power bank',
                'category': 'Packing',
                'detail': 'Cold weather drains phone batteries faster.',
            },
            {
                'title': 'Stock motion-sickness & altitude meds',
                'category': 'Packing',
                'detail': 'Keep a shared first-aid kit for winding mountain roads.',
            },
            {
                'title': 'Plan scenic cafe & bonfire evening',
                'category': 'Activity',
                'detail': 'Great low-cost group activity after a long trek.',
            },
        ],
    ),
    ThemeRule(
        key='city',
        keywords=('paris', 'london', 'tokyo', 'dubai', 'nyc', 'singapore', 'mumbai', 'delhi', 'bangalore', 'city', 'euro'),
        label='Urban & City Explorer',
        icon='bi-buildings-fill',
        theme_class='theme-city',
        tagline='Metro passes, museum tickets, cafes & nightlife.',
        suggestions=[
            {
                'title': 'Buy group metro / transit day passes',
                'category': 'Budget Tip',
                'detail': 'Cheaper than individual rides and easy to split evenly.',
            },
            {
                'title': 'Pre-book popular museum & observation deck slots',
                'category': 'Activity',
                'detail': 'Avoid sold-out queues by buying timed tickets together.',
            },
            {
                'title': 'Use Percentage or Exact split for fine dining',
                'category': 'Budget Tip',
                'detail': 'Keep drinks and shared appetizers fair with exact splits.',
            },
            {
                'title': 'Pack comfortable walking shoes & portable charger',
                'category': 'Packing',
                'detail': 'City trips easily cross 15,000+ steps a day.',
            },
        ],
    ),
    ThemeRule(
        key='home',
        keywords=('apartment', 'flat', 'room', 'home', 'house', 'pg', 'hostel', 'rent'),
        label='Shared Home & Roommates',
        icon='bi-house-heart-fill',
        theme_class='theme-home',
        tagline='Fair rent splits, utilities, groceries & chore tracking.',
        suggestions=[
            {
                'title': 'Log monthly rent & maintenance by room percentage',
                'category': 'Budget Tip',
                'detail': 'Use Percentage split if room sizes differ.',
            },
            {
                'title': 'Settle Wi-Fi, electricity & water bills before due date',
                'category': 'Budget Tip',
                'detail': 'Assign one member to pay and auto-split equally.',
            },
            {
                'title': 'Restock shared kitchen staples (oil, coffee, detergent)',
                'category': 'Packing',
                'detail': 'Track recurring household supplies in Groceries.',
            },
            {
                'title': 'Monthly settlement day on the 1st of every month',
                'category': 'Activity',
                'detail': 'Use Simplified Settlement Plan to clear balances in minimal transfers.',
            },
        ],
    ),
    ThemeRule(
        key='roadtrip',
        keywords=('road', 'camp', 'safari', 'drive', 'bike', 'tour', 'trip'),
        label='Adventure & Roadtrip',
        icon='bi-compass-fill',
        theme_class='theme-roadtrip',
        tagline='Fuel logs, tolls, snacks & pitstop memories.',
        suggestions=[
            {
                'title': 'Pool fuel & highway toll expenses in one category',
                'category': 'Budget Tip',
                'detail': 'Log each tank refill immediately so nobody forgets.',
            },
            {
                'title': 'Download offline maps & curated roadtrip playlist',
                'category': 'Activity',
                'detail': 'Essential for highway stretches with weak signal.',
            },
            {
                'title': 'Pack snacks, water crate, torch & car charger',
                'category': 'Packing',
                'detail': 'Saves money on overpriced highway stops.',
            },
        ],
    ),
]

DEFAULT_THEME = {
    'key': 'default',
    'label': 'Smart Group Ledger',
    'icon': 'bi-stars',
    'theme_class': 'theme-default',
    'tagline': 'Clean expense tracking, smart splits & instant settlements.',
    'suggestions': [
        {
            'title': 'Add all group members before logging shared bills',
            'category': 'Budget Tip',
            'detail': 'Makes Equal and Percentage splits effortless.',
        },
        {
            'title': 'Use Void instead of deleting to keep an audit trail',
            'category': 'Budget Tip',
            'detail': 'Every correction creates a transparent offsetting entry.',
        },
        {
            'title': 'Export PDF statement at the end of the month or trip',
            'category': 'Activity',
            'detail': 'Share a clean summary with everyone.',
        },
    ],
}


def detect_group_theme(group_name: str, description: str = '') -> dict:
    """Detect destination/context from group name & description and return theme + AI suggestions."""
    text = f'{group_name} {description}'.lower()
    for rule in THEME_RULES:
        if any(kw in text for kw in rule.keywords):
            suggestions = list(rule.suggestions)
            if 'goa' in text:
                suggestions.insert(0, {
                    'title': 'Goa Tip: Split North Goa (Baga/Anjuna) & South Goa (Palolem) days',
                    'category': 'AI Goa Tip',
                    'detail': 'North Goa is great for nightlife & shacks; South Goa is ideal for quiet beaches & kayaking.',
                })
            return {
                'key': rule.key,
                'label': rule.label,
                'icon': rule.icon,
                'theme_class': rule.theme_class,
                'tagline': rule.tagline,
                'suggestions': suggestions,
            }
    return DEFAULT_THEME
