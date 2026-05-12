from django.core.management.base import BaseCommand
from myapp.models import MenuItem

class Command(BaseCommand):
    help = 'Add sample menu items to the database'

    def handle(self, *args, **options):
        menu_items = [
            {
                'name': 'Signature Pizza',
                'description': 'Crafted with premium ingredients, fresh herbs, and bold seasoning for unbeatable flavor.',
                'price': 20.00
            },
            {
                'name': 'Signature Burger',
                'description': 'Juicy beef patty with fresh lettuce, tomato, and our special sauce.',
                'price': 15.00
            },
            {
                'name': 'Grilled Chicken Pasta',
                'description': 'Al dente pasta with succulent grilled chicken and creamy Alfredo sauce.',
                'price': 18.00
            },
            {
                'name': 'Crispy French Fries',
                'description': 'Golden, crispy fries seasoned with sea salt and herbs.',
                'price': 8.00
            },
            {
                'name': 'Garden Salad',
                'description': 'Fresh mixed greens with cherry tomatoes, cucumbers, and vinaigrette dressing.',
                'price': 12.00
            },
            {
                'name': 'Iced Lemonade',
                'description': 'Refreshing homemade lemonade served with ice and fresh mint.',
                'price': 5.00
            },
        ]
        
        for item_data in menu_items:
            item, created = MenuItem.objects.get_or_create(
                name=item_data['name'],
                defaults={
                    'description': item_data['description'],
                    'price': item_data['price']
                }
            )
            if created:
                self.stdout.write(self.style.SUCCESS(f'Created: {item.name}'))
            else:
                self.stdout.write(self.style.WARNING(f'Already exists: {item.name}'))
