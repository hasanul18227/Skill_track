web: python manage.py migrate --noinput && python manage.py seed_demo --reset-passwords && exec daphne -b 0.0.0.0 -p $PORT skilltrack_config.asgi:application
