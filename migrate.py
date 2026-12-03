import mysql.connector

def run_migrations():
    """
    Executes database migrations to recreate the entire database schema and seed initial data.
    
    This script will:
    1. Drop the existing 'mental' database if it exists.
    2. Create a fresh 'mental' database.
    3. Create all necessary tables (users, posts, comments, reactions, tags, post_tags, reported_posts).
    4. Populate the tables with initial seed data.
    """
    try:
        # Establish connection to the MySQL server
        db = mysql.connector.connect(
            host="localhost",
            user="root",
            password="root"
        )
        cursor = db.cursor()        
        # 1. Recreate the database
        print("Dropping database 'mental' if it exists...")
        cursor.execute("DROP DATABASE IF EXISTS mental")
        print("Creating database 'mental'...")
        cursor.execute("CREATE DATABASE mental")
        cursor.execute("USE mental")        
        # 2. Create 'users' table
        print("Creating 'users' table...")
        cursor.execute("""
        CREATE TABLE users (
            user_id INT AUTO_INCREMENT PRIMARY KEY,
            username VARCHAR(255) UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)       
        # 3. Create 'posts' table
        print("Creating 'posts' table...")
        cursor.execute("""
        CREATE TABLE posts (
            post_id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            content TEXT NOT NULL,
            is_anonymous BOOLEAN DEFAULT FALSE,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
        """)        
        # 4. Create 'comments' table
        print("Creating 'comments' table...")
        cursor.execute("""
        CREATE TABLE comments (
            comment_id INT AUTO_INCREMENT PRIMARY KEY,
            post_id INT NOT NULL,
            user_id INT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
        )
        """)        
        # 5. Create 'reactions' table
        print("Creating 'reactions' table...")
        cursor.execute("""
        CREATE TABLE reactions (
            user_id INT NOT NULL,
            post_id INT NOT NULL,
            reaction ENUM('like', 'dislike') NOT NULL,
            PRIMARY KEY (user_id, post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id),
            FOREIGN KEY (post_id) REFERENCES posts(post_id)
        )
        """)        
        # 6. Create 'tags' table
        print("Creating 'tags' table...")
        cursor.execute("""
        CREATE TABLE tags (
            tag_id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) UNIQUE NOT NULL
        )
        """)        
        # 7. Create 'post_tags' junction table
        print("Creating 'post_tags' table...")
        cursor.execute("""
        CREATE TABLE post_tags (
            post_id INT NOT NULL,
            tag_id INT NOT NULL,
            PRIMARY KEY (post_id, tag_id),
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (tag_id) REFERENCES tags(tag_id)
        )
        """)        
        # 8. Create 'reported_posts' table
        print("Creating 'reported_posts' table...")
        cursor.execute("""
        CREATE TABLE reported_posts (
            report_id INT AUTO_INCREMENT PRIMARY KEY,
            post_id INT NOT NULL,
            user_id INT NOT NULL,
            reason TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (post_id) REFERENCES posts(post_id),
            FOREIGN KEY (user_id) REFERENCES users(user_id)
            ON DELETE CASCADE
        )
        """)        
        # --- SEED DATA ---
        print("Seeding initial data...")
        
        # Seed Users
        users_data = [('admin',), ('john_doe',), ('jane_smith',), ('alex_ready',)]
        cursor.executemany("INSERT INTO users (username) VALUES (%s)", users_data)
        
        # Seed Tags
        tags_data = [('Anxiety',), ('Stress',), ('Depression',), ('Self-Care',), ('Motivation',)]
        cursor.executemany("INSERT INTO tags (name) VALUES (%s)", tags_data)
        
        # Seed Posts
        # user_id 2: john_doe, user_id 3: jane_smith
        posts_data = [
            (2, "Feeling a bit overwhelmed with work lately. Any tips for managing stress?", 0),
            (3, "Just wanted to share that I had a great therapy session today. Progress feels good!", 0),
            (2, "Sometimes I feel like I'm the only one struggling, but reading these posts helps.", 1) # Anonymous
        ]
        cursor.executemany("INSERT INTO posts (user_id, content, is_anonymous) VALUES (%s, %s, %s)", posts_data)
        
        # Seed Post Tags
        # post 1 gets tags 1 (Anxiety) and 2 (Stress)
        # post 2 gets tag 4 (Self-Care)
        # post 3 gets tag 3 (Depression)
        post_tags_data = [(1, 1), (1, 2), (2, 4), (3, 3)]
        cursor.executemany("INSERT INTO post_tags (post_id, tag_id) VALUES (%s, %s)", post_tags_data)
        
        # Seed Comments
        comments_data = [
            (1, 3, "I find that taking 5-minute breaks every hour really helps!"),
            (1, 4, "You're not alone, John. We're all in this together."),
            (2, 2, "That's amazing, Jane! Keep going.")
        ]
        cursor.executemany("INSERT INTO comments (post_id, user_id, content) VALUES (%s, %s, %s)", comments_data)
        
        # Seed Reactions
        reactions_data = [
            (3, 1, 'like'),
            (4, 1, 'like'),
            (2, 3, 'like')
        ]
        cursor.executemany("INSERT INTO reactions (user_id, post_id, reaction) VALUES (%s, %s, %s)", reactions_data)
        
        db.commit()
        print("Database recreated and seeded successfully.")
        
    except Exception as e:
        print(f"Migration failed: {e}")
    finally:
        if 'db' in locals() and db.is_connected():
            cursor.close()
            db.close()

if __name__ == "__main__":
    run_migrations()
