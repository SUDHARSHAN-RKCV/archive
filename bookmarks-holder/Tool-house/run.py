# run.py

from app import create_app

app = create_app()

# DEBUG: List all registered routes
#print("\nRegistered Routes:")
#for rule in app.url_map.iter_rules():
#    print(rule)

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000 , debug=True)
