# Project Specification

This document provides a detailed overview of the technical specifications, including the tech stack and the database schema for the **Mental Health Support Platform** application.

## Tech Stack

The application is built using the following technologies:

- **Backend Framework**: [Flask](https://flask.palletsprojects.com/) (Python)
- **Database**: [MySQL](https://www.mysql.com/)
- **Database Connector**: `mysql-connector-python`
- **Frontend Engine**: Jinja2 (HTML Templates)
- **Styling**: CSS (located in `static/style.css`)
- **Environment**: Windows (as per system context)

---

## Database Schema (MySQL)

The database, named `mental`, consists of the following tables and relationships.

### 1. `users`
Stores user profile information.
- `user_id` (INT, Primary Key, Auto-increment): Unique identifier for each user.
- `username` (VARCHAR): Unique username for the user.
- `created_at` (TIMESTAMP): Date and time when the user registered.

### 2. `posts`
Stores posts created by users.
- `post_id` (INT, Primary Key, Auto-increment): Unique identifier for each post.
- `user_id` (INT, Foreign Key): References `users.user_id`.
- `content` (TEXT): The main content of the post.
- `is_anonymous` (BOOLEAN): Flag indicating if the post should hide the author's name.
- `created_at` (TIMESTAMP): Date and time when the post was created.

### 3. `comments`
Stores comments made on posts.
- `comment_id` (INT, Primary Key, Auto-increment): Unique identifier for each comment.
- `post_id` (INT, Foreign Key): References `posts.post_id`.
- `user_id` (INT, Foreign Key): References `users.user_id`.
- `content` (TEXT): The comment text.
- `created_at` (TIMESTAMP): Date and time when the comment was added.

### 4. `reactions`
Stores user reactions (likes/dislikes) on posts.
- `user_id` (INT, Foreign Key): References `users.user_id`.
- `post_id` (INT, Foreign Key): References `posts.post_id`.
- `reaction` (ENUM: 'like', 'dislike'): The type of reaction.
- **Composite Primary Key**: (`user_id`, `post_id`) to ensure one reaction per user per post.

### 5. `tags`
Stores predefined tags for categorizing posts.
- `tag_id` (INT, Primary Key, Auto-increment): Unique identifier for each tag.
- `name` (VARCHAR): The name of the tag (e.g., 'Anxiety', 'Stress').

### 6. `post_tags` (Junction Table)
Links posts to tags (Many-to-Many relationship).
- `post_id` (INT, Foreign Key): References `posts.post_id`.
- `tag_id` (INT, Foreign Key): References `tags.tag_id`.

### 7. `reported_posts`
Stores reports made by users against posts.
- `report_id` (INT, Primary Key, Auto-increment): Unique identifier for each report.
- `post_id` (INT, Foreign Key): References `posts.post_id`.
- `user_id` (INT, Foreign Key): References `users.user_id`.
- `reason` (TEXT): The reason for reporting.
- `created_at` (TIMESTAMP): Date and time when the report was filed.

---

## Relationships Diagram (Conceptual)

- **Users -> Posts**: 1-to-Many (One user can create multiple posts).
- **Users -> Comments**: 1-to-Many (One user can write multiple comments).
- **Users -> Reactions**: 1-to-Many (One user can react to multiple posts).
- **Posts -> Comments**: 1-to-Many (One post can have multiple comments).
- **Posts -> Reactions**: 1-to-Many (One post can have multiple reactions).
- **Posts <-> Tags**: Many-to-Many (One post can have many tags; one tag can be assigned to many posts) via `post_tags`.
- **Users -> Reported Posts**: 1-to-Many (One user can report multiple posts).
- **Posts -> Reported Posts**: 1-to-Many (One post can be reported multiple times).

---

## Key Features Logic

1. **Anonymous Posting**: When `is_anonymous` is set to `1`, the frontend hides the author's username, although it remains linked to the user in the database for management.
2. **Cascading Deletions**: The application manually handles the deletion of related records (comments, reactions, tags, reports) when a user or a post is deleted by an admin to maintain database integrity.
3. **Search & Filtering**:
   - Search: Matches `posts.content` or `users.username` (only for non-anonymous posts).
   - Filtering: Allows filtering by minimum like counts and specific tags.
