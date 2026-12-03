from flask import Flask
from routes import main_bp
from db import close_db

# Initialize the Flask application
app = Flask(__name__)

# Set a secret key for session management and flash messages
# This is required for secure cookie signing
app.secret_key = "lol"

# Register the main Blueprint containing all application routes
app.register_blueprint(main_bp)

# Register a teardown function to close the database connection
# after each request to ensure connection resources are released.
app.teardown_appcontext(close_db)

if __name__ == "__main__":
    # Start the development server with debug mode enabled
    # Debug mode provides auto-reloading and an interactive debugger
    app.run(debug=True)
