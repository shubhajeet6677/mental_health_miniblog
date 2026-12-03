from flask import Blueprint, render_template, request, session, redirect, url_for, g, flash
from db import get_db

main_bp = Blueprint('main', __name__)

@main_bp.route("/")
def index():
    """
    The home page of the application.
    Fetches all posts with their associated user, likes, dislikes, comment count, and tags.
    Supports searching by content/username, filtering by minimum likes, and filtering by tag.
    """
    con = get_db()
    cursor = con.cursor(dictionary=True)
    
    # Extract query parameters for search and filtering
    search_query = request.args.get('search')
    min_likes = request.args.get('min_likes', type=int)
    tag_filter = request.args.get('tag')
    
    # Complex SQL query to fetch posts and aggregated data (likes, dislikes, comment counts, tags)
    # Uses LEFT JOINs to ensure posts without reactions or comments are still included.
    # COALESCE is used to replace NULL values from the JOINs with 0.
    base_query = """
        SELECT 
            p.post_id,
            p.content,
            p.created_at,
            p.is_anonymous,
            u.username,
            COALESCE(r.likes, 0) as likes,
            COALESCE(r.dislikes, 0) as dislikes,
            COALESCE(c.comment_count, 0) as comment_count,
            GROUP_CONCAT(DISTINCT t.name) as tags,
            GROUP_CONCAT(DISTINCT t.tag_id) as tag_ids
        FROM posts p
        JOIN users u ON p.user_id = u.user_id
        LEFT JOIN (
            SELECT post_id, 
                   SUM(CASE WHEN reaction = 'like' THEN 1 ELSE 0 END) as likes,
                   SUM(CASE WHEN reaction = 'dislike' THEN 1 ELSE 0 END) as dislikes
            FROM reactions
            GROUP BY post_id
        ) r ON p.post_id = r.post_id
        LEFT JOIN (
            SELECT post_id, COUNT(*) as comment_count
            FROM comments
            GROUP BY post_id
        ) c ON p.post_id = c.post_id
        LEFT JOIN post_tags pt ON p.post_id = pt.post_id
        LEFT JOIN tags t ON pt.tag_id = t.tag_id
    """
    
    where_clauses = []
    params = []
    
    # Apply search filter if provided
    if search_query:
        # Search in post content or username (only if post is not anonymous)
        where_clauses.append("(p.content LIKE %s OR (u.username LIKE %s AND p.is_anonymous = 0))")
        params.extend([f"%{search_query}%", f"%{search_query}%"])
    
    # Apply minimum likes filter if provided
    if min_likes is not None:
        where_clauses.append("COALESCE(r.likes, 0) >= %s")
        params.append(min_likes)

    # Apply tag filter if provided
    if tag_filter:
        where_clauses.append("p.post_id IN (SELECT pt2.post_id FROM post_tags pt2 JOIN tags t2 ON pt2.tag_id = t2.tag_id WHERE t2.name = %s)")
        params.append(tag_filter)

    # Combine all WHERE clauses
    if where_clauses:
        base_query += " WHERE " + " AND ".join(where_clauses)
        
    # Group by all non-aggregated columns to allow GROUP_CONCAT and SUM to work correctly
    base_query += " GROUP BY p.post_id, p.content, p.created_at, p.is_anonymous, u.username, r.likes, r.dislikes, c.comment_count"
    
    # Order by newest posts first
    base_query += " ORDER BY p.created_at DESC"
    
    cursor.execute(base_query, params)
    posts = cursor.fetchall()

    # Fetch all available tags for the filter dropdown in the UI
    cursor.execute("SELECT * FROM tags")
    all_tags = cursor.fetchall()
    
    # Convert the comma-separated tags string from GROUP_CONCAT into a Python list
    for post in posts:
        if post['tags']:
            post['tags'] = post['tags'].split(',')
    cursor.close()

    return render_template("index.html", posts=posts, all_tags=all_tags, 
                         search_query=search_query, min_likes=min_likes, current_tag=tag_filter)

@main_bp.route("/signup", methods=["GET", "POST"])
def signup():
    """
    Handles user registration.
    On POST: Creates a new user in the database.
    On GET: Displays the signup form.
    """
    if request.method == "POST":
        username = request.form.get("username")
        con = get_db()
        cursor = con.cursor()
        try:
            # Insert the new username into the users table
            cursor.execute("INSERT INTO users (username) VALUES (%s)", (username,))
            con.commit()
            flash("User created successfully. Please login.", "success")
            return redirect(url_for("main.login"))
        except Exception as e:
            # Rollback in case of error (e.g., duplicate username if unique constraint exists)
            con.rollback()
            flash(f"Error creating user: {e}", "error")
        finally:
            cursor.close()
    
    return render_template("signup.html")

@main_bp.route("/login", methods=["GET", "POST"])
def login():
    """
    Handles user authentication.
    On POST: Verifies the username and sets up the session.
    On GET: Displays the login form.
    """
    if request.method == "POST":
        username = request.form.get("username")
        con = get_db()
        cursor = con.cursor(dictionary=True)
        
        # Check if the user exists in the database
        cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
        user = cursor.fetchone()
        cursor.close()

        if user:
            # Store user information in the session
            session["user_id"] = user["user_id"]
            session["username"] = user["username"]
            flash(f"Welcome back, {user['username']}!", "success")
            return redirect(url_for("main.index"))
        else:
            flash("Invalid username", "error")

    return render_template("login.html")

@main_bp.route("/create_post", methods=["GET", "POST"])
def create_post():
    """
    Handles post creation.
    Requires the user to be logged in.
    Supports multi-tag selection and anonymous posting.
    """
    if not session.get("user_id"):
        flash("You must be logged in to create a post", "error")
        return redirect(url_for("main.login"))
    con = get_db()
    cursor = con.cursor(dictionary=True)
    if request.method == "POST":
        content = request.form.get("content")
        selected_tags = request.form.getlist("tags") # Get list of tag_ids from multi-select
        is_anonymous = 1 if request.form.get("is_anonymous") else 0
        user_id = session.get("user_id")        
        if content:
            try:
                # Insert the post content and anonymity status
                cursor.execute("INSERT INTO posts (user_id, content, is_anonymous) VALUES (%s, %s, %s)", (user_id, content, is_anonymous))
                post_id = cursor.lastrowid                
                # Associate the post with selected tags in the post_tags junction table
                if selected_tags:
                    # Prepare list of tuples (post_id, tag_id) for efficient batch insertion
                    tag_values = [(post_id, int(tag_id)) for tag_id in selected_tags]
                    cursor.executemany("INSERT INTO post_tags (post_id, tag_id) VALUES (%s, %s)", tag_values)
                con.commit()
                flash("Post created successfully!", "success")
                cursor.close()
                return redirect(url_for("main.index"))
            except Exception as e:
                con.rollback()
                flash(f"Error creating post: {e}", "error")
                cursor.close()
        else:
            flash("Content cannot be empty", "error")
            cursor.close()    
    # GET: Fetch all available tags to populate the selection form
    cursor.execute("SELECT * FROM tags")
    tags = cursor.fetchall()
    cursor.close()            
    return render_template("create_post.html", tags=tags)

@main_bp.route("/post/<int:post_id>")
def view_post(post_id):
    """
    Displays a single post with its full details, tags, and comments.
    """
    con = get_db()
    cursor = con.cursor(dictionary=True)
    
    # Fetch post details, including aggregated likes/dislikes and tags
    cursor.execute("""
        SELECT 
            posts.post_id,
            posts.content,
            posts.created_at,
            posts.is_anonymous,
            users.username,
            SUM(CASE WHEN reactions.reaction = 'like' THEN 1 ELSE 0 END) AS likes,
            SUM(CASE WHEN reactions.reaction = 'dislike' THEN 1 ELSE 0 END) AS dislikes,
            GROUP_CONCAT(DISTINCT tags.name) as tags
        FROM posts
        JOIN users ON posts.user_id = users.user_id
        LEFT JOIN reactions ON posts.post_id = reactions.post_id
        LEFT JOIN post_tags ON posts.post_id = post_tags.post_id
        LEFT JOIN tags ON post_tags.tag_id = tags.tag_id
        WHERE posts.post_id = %s
        GROUP BY posts.post_id, posts.content, posts.created_at, posts.is_anonymous, users.username
    """, (post_id,))
    post = cursor.fetchone()
    
    if not post:
        cursor.close()
        flash("Post not found", "error")
        return redirect(url_for("main.index"))
    
    # Process the comma-separated tags string into a list
    if post['tags']:
        post['tags'] = post['tags'].split(',')
        
    # Fetch all comments for this specific post, ordered by creation time
    cursor.execute("""
        SELECT 
            comments.content,
            comments.created_at,
            users.username
        FROM comments
        JOIN users ON comments.user_id = users.user_id
        WHERE comments.post_id = %s
        ORDER BY comments.created_at ASC
    """, (post_id,))
    comments = cursor.fetchall()
    
    cursor.close()
    
    return render_template("post.html", post=post, comments=comments)

@main_bp.route("/post/<int:post_id>/comment", methods=["POST"])
def add_comment(post_id):
    """
    Adds a comment to a specific post.
    Requires user authentication.
    """
    if not session.get("user_id"):
        flash("You must be logged in to comment", "error")
        return redirect(url_for("main.login"))

    content = request.form.get("content")
    user_id = session.get("user_id")

    if content:
        con = get_db()
        cursor = con.cursor()
        try:
            # Insert the comment into the database
            cursor.execute("INSERT INTO comments (post_id, user_id, content) VALUES (%s, %s, %s)", (post_id, user_id, content))
            con.commit()
            flash("Comment added", "success")
        except Exception as e:
            con.rollback()
            flash(f"Error adding comment: {e}", "error")
        finally:
            cursor.close()
    
    return redirect(url_for("main.view_post", post_id=post_id))

@main_bp.route("/react/<int:post_id>/<reaction>")
def react(post_id, reaction):
    """
    Handles user reactions (like/dislike) on a post.
    If the user already has the same reaction, it is removed (toggle).
    If the user has a different reaction, it is updated.
    If no reaction exists, a new one is created.
    """
    user_id = session.get("user_id")
    if not user_id:
        flash("Login to react", "error")
        return redirect(url_for("main.login"))

    con = get_db()
    cursor = con.cursor()
    try:
        # Validate the reaction type
        if reaction not in ['like', 'dislike']:
            return redirect(url_for("main.index"))

        # Check for an existing reaction by this user on this post
        cursor.execute("SELECT reaction FROM reactions WHERE user_id = %s AND post_id = %s", (user_id, post_id))
        existing = cursor.fetchone()

        if existing:
            if existing[0] == reaction:
                # Toggle off: remove the reaction if it's the same
                cursor.execute("DELETE FROM reactions WHERE user_id = %s AND post_id = %s", (user_id, post_id))
            else:
                # Update: change like to dislike or vice versa
                cursor.execute("UPDATE reactions SET reaction = %s WHERE user_id = %s AND post_id = %s", (reaction, user_id, post_id))
        else:
            # New reaction: insert into the database
            cursor.execute("INSERT INTO reactions (user_id, post_id, reaction) VALUES (%s, %s, %s)", (user_id, post_id, reaction))
        
        con.commit()
    except Exception as e:
        con.rollback()
    finally:
        cursor.close()
    
    # Redirect back to the referring page or home
    return redirect(request.referrer or url_for("main.index"))

@main_bp.route("/logout")
def logout():
    """
    Clears the user session and logs the user out.
    """
    session.clear()
    flash("You have been logged out", "success")
    return redirect(url_for("main.index"))

@main_bp.route("/admin/users")
def admin_users():
    """
    Admin only: Displays a list of all registered users.
    """
    if session.get("username") != "admin":
        flash("Unauthorized access", "error")
        return redirect(url_for("main.index"))
    
    con = get_db()
    cursor = con.cursor(dictionary=True)
    
    # Fetch all users, attempting to sort by creation date if the column exists
    try:
        cursor.execute("SELECT * FROM users ORDER BY created_at DESC")
        users = cursor.fetchall()
    except:
        cursor.execute("SELECT * FROM users") 
        users = cursor.fetchall()
    cursor.close()
    
    return render_template("admin_users.html", users=users)

@main_bp.route("/admin/delete_user/<int:user_id>", methods=["POST"])
def delete_user(user_id):
    """
    Admin only: Deletes a user and all their associated data (posts, comments, reactions).
    This handles manual cascading deletion.
    """
    if session.get("username") != "admin":
        flash("Unauthorized access", "error")
        return redirect(url_for("main.index"))
        
    con = get_db()
    cursor = con.cursor()
    try:
        # 1. Delete user's own reactions and comments
        cursor.execute("DELETE FROM reactions WHERE user_id = %s", (user_id,))
        cursor.execute("DELETE FROM comments WHERE user_id = %s", (user_id,))
        
        # 2. Delete all reactions, comments, and tags associated with the user's posts
        cursor.execute("SELECT post_id FROM posts WHERE user_id = %s", (user_id,))
        user_posts = cursor.fetchall()
        for (pid,) in user_posts:
             cursor.execute("DELETE FROM reactions WHERE post_id = %s", (pid,))
             cursor.execute("DELETE FROM comments WHERE post_id = %s", (pid,))
             cursor.execute("DELETE FROM post_tags WHERE post_id = %s", (pid,))
        
        # 3. Delete the user's posts
        cursor.execute("DELETE FROM posts WHERE user_id = %s", (user_id,))
        
        # 4. Finally, delete the user themselves
        cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
        
        con.commit()
        flash("User deleted successfully", "success")
    except Exception as e:
        con.rollback()
        flash(f"Error deleting user: {e}", "error")
    finally:
        cursor.close()
        
    return redirect(url_for("main.admin_users"))

@main_bp.route("/report_post/<int:post_id>", methods=["POST"])
def report_post(post_id):
    """
    Allows a logged-in user to report a post for inappropriate content.
    """
    if not session.get("user_id"):
        flash("Please login to report posts", "error")
        return redirect(url_for("main.login"))
        
    con = get_db()
    cursor = con.cursor()
    user_id = session.get("user_id")
    # Default reason for reporting
    reason = "Inappropriate content" 
    
    try:
        # Insert the report record into the reported_posts table
        cursor.execute("INSERT INTO reported_posts (post_id, user_id, reason) VALUES (%s, %s, %s)", (post_id, user_id, reason))
        con.commit()
        flash("Post reported to admin.", "success")
    except Exception as e:
        con.rollback()
        flash(f"Error reporting post: {e}", "error")
    finally:
        cursor.close()
        
    return redirect(request.referrer or url_for("main.index"))

@main_bp.route("/admin/reports")
def admin_reports():
    """
    Admin only: Displays a list of all reported posts with reporter and author details.
    """
    if session.get("username") != "admin":
        flash("Unauthorized access", "error")
        return redirect(url_for("main.index"))
        
    con = get_db()
    cursor = con.cursor(dictionary=True)
    
    # Fetch detailed report information using multiple JOINs
    cursor.execute("""
        SELECT 
            rp.report_id,
            rp.reason,
            rp.created_at as report_date,
            u.username as reporter,
            p.post_id,
            p.content,
            p.created_at as post_date,
            pu.username as posted_by
        FROM reported_posts rp
        JOIN users u ON rp.user_id = u.user_id
        JOIN posts p ON rp.post_id = p.post_id
        JOIN users pu ON p.user_id = pu.user_id
        ORDER BY rp.created_at DESC
    """)
    reports = cursor.fetchall()
    cursor.close()
    
    return render_template("admin_reports.html", reports=reports)

@main_bp.route("/admin/dismiss_report/<int:report_id>", methods=["POST"])
def dismiss_report(report_id):
    """
    Admin only: Dismisses a report without deleting the post.
    """
    if session.get("username") != "admin":
        return redirect(url_for("main.index"))
    
    con = get_db()
    cursor = con.cursor()
    try:
        # Delete the report entry from the database
        cursor.execute("DELETE FROM reported_posts WHERE report_id = %s", (report_id,))
        con.commit()
        flash("Report dismissed", "success")
    except Exception as e:
        con.rollback()
        flash("Error dismissing report", "error")
    finally:
        cursor.close()
    return redirect(url_for("main.admin_reports"))

@main_bp.route("/admin/delete_post/<int:post_id>", methods=["POST"])
def delete_post(post_id):
    """
    Admin only: Deletes a post and all its associated data (reactions, comments, tags, reports).
    """
    if session.get("username") != "admin":
        flash("Unauthorized access", "error")
        return redirect(url_for("main.index"))

    con = get_db()
    cursor = con.cursor()
    try:
        # Delete all dependencies associated with the post
        cursor.execute("DELETE FROM reactions WHERE post_id = %s", (post_id,))
        cursor.execute("DELETE FROM comments WHERE post_id = %s", (post_id,))
        cursor.execute("DELETE FROM post_tags WHERE post_id = %s", (post_id,))
        cursor.execute("DELETE FROM reported_posts WHERE post_id = %s", (post_id,)) # Clean up reports
        
        # Finally delete the post itself
        cursor.execute("DELETE FROM posts WHERE post_id = %s", (post_id,))
        con.commit()
        flash("Post deleted by Admin", "success")
    except Exception as e:
        con.rollback()
        flash(f"Error deleting post: {e}", "error")
    finally:
        cursor.close()
    
    # Redirect back to the previous page (either reports or home)
    if "admin/reports" in request.referrer:
        return redirect(url_for("main.admin_reports"))
    return redirect(url_for("main.index"))
