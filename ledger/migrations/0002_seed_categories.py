from django.db import migrations


DEFAULT_CATEGORIES = [
    ('Food & Dining', 'food-dining', 'bi-cup-hot'),
    ('Groceries', 'groceries', 'bi-basket'),
    ('Rent & Housing', 'rent-housing', 'bi-house-door'),
    ('Utilities & Internet', 'utilities-internet', 'bi-lightning-charge'),
    ('Travel & Transport', 'travel-transport', 'bi-car-front'),
    ('Entertainment', 'entertainment', 'bi-film'),
    ('Supplies & Shared', 'supplies-shared', 'bi-box-seam'),
    ('Other', 'other', 'bi-tag'),
]


def seed_categories(apps, schema_editor):
    Category = apps.get_model('ledger', 'Category')
    for name, slug, icon in DEFAULT_CATEGORIES:
        Category.objects.get_or_create(slug=slug, defaults={'name': name, 'icon': icon})


def unseed_categories(apps, schema_editor):
    Category = apps.get_model('ledger', 'Category')
    Category.objects.filter(slug__in=[slug for _, slug, _ in DEFAULT_CATEGORIES]).delete()


class Migration(migrations.Migration):

    dependencies = [
        ('ledger', '0001_initial'),
    ]

    operations = [
        migrations.RunPython(seed_categories, unseed_categories),
    ]
