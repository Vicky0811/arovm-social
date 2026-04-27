"""
ArovmV5 - Complete Database Setup (FULL RESET)
Drops & recreates all tables with dedicated ads table.
Run: python setup_database.py
"""
import pymysql, hashlib, sys, os

try:
    from config import DB_HOST, DB_NAME, DB_USER, DB_PASS
except (ImportError, RuntimeError) as _cfg_err:
    print(f"❌  Configuration error: {_cfg_err}")
    sys.exit(1)

print("=" * 70)
print("🚀 AROVMV5 - DATABASE SETUP (FULL RESET)")
print("=" * 70)

TABLES = {

"users": """
    CREATE TABLE IF NOT EXISTS users (
        id               INT AUTO_INCREMENT PRIMARY KEY,
        name             VARCHAR(100)  NOT NULL,
        email            VARCHAR(150)  NOT NULL UNIQUE,
        password_hash    VARCHAR(255)  NOT NULL,
        user_type        ENUM('user','creator','admin') DEFAULT 'user',
        bio              TEXT,
        avatar_key       VARCHAR(500),
        cover_key        VARCHAR(500),
        mobile           VARCHAR(20),
        theme            VARCHAR(20)   DEFAULT 'dark',
        subscriber_count INT           DEFAULT 0,
        friend_count     INT           DEFAULT 0,
        created_at       TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_email (email),
        INDEX idx_type  (user_type)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"files": """
    CREATE TABLE IF NOT EXISTS files (
        id            INT AUTO_INCREMENT PRIMARY KEY,
        creator_id    INT           NOT NULL,
        title         VARCHAR(300)  NOT NULL,
        description   TEXT,
        s3_key        VARCHAR(700),
        thumbnail_key VARCHAR(700),
        file_type     VARCHAR(120)  DEFAULT 'video/mp4',
        genre         VARCHAR(60)   DEFAULT NULL,
        artist        VARCHAR(200)  DEFAULT NULL,
        tags          TEXT,
        duration      INT           DEFAULT 0,
        is_private    BOOLEAN       DEFAULT FALSE,
        is_sponsored  BOOLEAN       DEFAULT FALSE,
        is_ad         BOOLEAN       DEFAULT FALSE,
        external_url  VARCHAR(1000) DEFAULT NULL,
        view_count    INT           DEFAULT 0,
        like_count    INT           DEFAULT 0,
        created_at    TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_creator   (creator_id),
        INDEX idx_type      (file_type),
        INDEX idx_genre     (genre),
        INDEX idx_sponsored (is_sponsored),
        INDEX idx_ad        (is_ad),
        INDEX idx_views     (view_count),
        INDEX idx_likes     (like_count),
        INDEX idx_created   (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

# ── DEDICATED ADS TABLE ──────────────────────────────────────────────────────
# All promoted/ad content lives here — both admin-created and sponsor-approved.
#
# position_index  : 1-25, slot in content grid where ad shows.
#                   1 = first card (left side of row 1). NULL = banner-only.
# source          : 'admin' = created via admin Create Ad panel
#                   'sponsor' = approved from a sponsor_request
# file_id         : optional reference to files table (for S3 media ads)
# sponsor_request_id : set when source='sponsor'
# is_active       : soft toggle; inactive ads don't show anywhere
"ads": """
    CREATE TABLE IF NOT EXISTS ads (
        id                  INT AUTO_INCREMENT PRIMARY KEY,
        title               VARCHAR(300)  NOT NULL,
        brand               VARCHAR(200),
        description         TEXT,
        thumbnail_key       VARCHAR(700),
        external_url        VARCHAR(1000),
        file_id             INT           DEFAULT NULL,
        sponsor_request_id  INT           DEFAULT NULL,
        source              ENUM('admin','sponsor') DEFAULT 'admin',
        position_index      INT           DEFAULT NULL COMMENT '1-25, grid slot; NULL = banner carousel only',
        is_active           BOOLEAN       DEFAULT TRUE,
        created_by          INT           NOT NULL,
        created_at          TIMESTAMP     DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_position  (position_index),
        INDEX idx_active    (is_active),
        INDEX idx_source    (source),
        UNIQUE KEY uq_position (position_index)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"posts": """
    CREATE TABLE IF NOT EXISTS posts (
        id            INT AUTO_INCREMENT PRIMARY KEY,
        user_id       INT  NOT NULL,
        caption       TEXT,
        like_count    INT  DEFAULT 0,
        comment_count INT  DEFAULT 0,
        created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"post_images": """
    CREATE TABLE IF NOT EXISTS post_images (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        post_id     INT          NOT NULL,
        image_key   VARCHAR(500) NOT NULL,
        image_order INT          DEFAULT 0,
        INDEX idx_post (post_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"stories": """
    CREATE TABLE IF NOT EXISTS stories (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT  NOT NULL,
        media_key  VARCHAR(500) NOT NULL,
        media_type ENUM('image','video') DEFAULT 'image',
        caption    TEXT,
        is_public  BOOLEAN      DEFAULT TRUE,
        view_count INT          DEFAULT 0,
        expires_at TIMESTAMP    NOT NULL,
        created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_user    (user_id),
        INDEX idx_expires (expires_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"story_views": """
    CREATE TABLE IF NOT EXISTS story_views (
        id        INT AUTO_INCREMENT PRIMARY KEY,
        story_id  INT NOT NULL,
        viewer_id INT NOT NULL,
        viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_view (story_id, viewer_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"notifications": """
    CREATE TABLE IF NOT EXISTS notifications (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT          NOT NULL,
        title      VARCHAR(200) NOT NULL,
        message    TEXT         NOT NULL,
        link_url   VARCHAR(500),
        is_read    BOOLEAN      DEFAULT FALSE,
        expires_at TIMESTAMP    NULL,
        created_at TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_user (user_id),
        INDEX idx_read (is_read)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"broadcasts": """
    CREATE TABLE IF NOT EXISTS broadcasts (
        id       INT AUTO_INCREMENT PRIMARY KEY,
        admin_id INT          NOT NULL,
        title    VARCHAR(200) NOT NULL,
        message  TEXT         NOT NULL,
        sent_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"sponsor_requests": """
    CREATE TABLE IF NOT EXISTS sponsor_requests (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        creator_id  INT    NOT NULL,
        file_id     INT,
        message     TEXT,
        status      ENUM('pending','approved','rejected') DEFAULT 'pending',
        admin_notes TEXT,
        created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_status (status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"friendships": """
    CREATE TABLE IF NOT EXISTS friendships (
        id        INT AUTO_INCREMENT PRIMARY KEY,
        user_id   INT NOT NULL,
        friend_id INT NOT NULL,
        status    ENUM('pending','accepted') DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_friendship (user_id, friend_id),
        INDEX idx_status (status)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"subscriptions": """
    CREATE TABLE IF NOT EXISTS subscriptions (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        creator_id INT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_sub (user_id, creator_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"comments": """
    CREATE TABLE IF NOT EXISTS comments (
        id           INT AUTO_INCREMENT PRIMARY KEY,
        user_id      INT  NOT NULL,
        file_id      INT  DEFAULT NULL,
        post_id      INT  DEFAULT NULL,
        comment_text TEXT NOT NULL,
        like_count   INT  DEFAULT 0,
        created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_file (file_id),
        INDEX idx_post (post_id),
        INDEX idx_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"comment_likes": """
    CREATE TABLE IF NOT EXISTS comment_likes (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        comment_id INT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_clike (user_id, comment_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"post_likes": """
    CREATE TABLE IF NOT EXISTS post_likes (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        post_id    INT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_plike (user_id, post_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"file_likes": """
    CREATE TABLE IF NOT EXISTS file_likes (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT NOT NULL,
        file_id    INT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_flike (user_id, file_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

# ── PLAYLISTS (video/journal content only) ───────────────────────────────────
# Playlists are created from the video upload form.
# They appear on ArovmVideo.html and the home page.
"playlists": """
    CREATE TABLE IF NOT EXISTS playlists (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        creator_id  INT          NOT NULL,
        name        VARCHAR(200) NOT NULL,
        description TEXT,
        is_public   BOOLEAN      DEFAULT TRUE,
        file_count  INT          DEFAULT 0,
        created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_creator (creator_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"playlist_items": """
    CREATE TABLE IF NOT EXISTS playlist_items (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        playlist_id INT NOT NULL,
        file_id     INT NOT NULL,
        item_order  INT DEFAULT 0,
        UNIQUE KEY uq_item (playlist_id, file_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

# ── ALBUMS (music content only) ───────────────────────────────────────────────
# Albums are auto-created when uploading music.
# album_type:
#   'artist'  → one per artist name  (e.g. "Arijit Singh")
#   'genre'   → one per genre        (e.g. "Bollywood")
#   'named'   → movie/album name     (e.g. "Aashiqui 2")
#   'user'    → manual user-created personal collection
# They appear on ArovmMusic.html recommendations and album rows.
"albums": """
    CREATE TABLE IF NOT EXISTS albums (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        creator_id  INT          NOT NULL,
        name        VARCHAR(200) NOT NULL,
        description TEXT,
        album_type  ENUM('artist','genre','named','user') DEFAULT 'named',
        genre       VARCHAR(60)  DEFAULT NULL,
        is_public   BOOLEAN      DEFAULT TRUE,
        track_count INT          DEFAULT 0,
        created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_creator  (creator_id),
        INDEX idx_type     (album_type),
        INDEX idx_genre    (genre),
        INDEX idx_public   (is_public)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"album_items": """
    CREATE TABLE IF NOT EXISTS album_items (
        id          INT AUTO_INCREMENT PRIMARY KEY,
        album_id    INT NOT NULL,
        file_id     INT NOT NULL,
        item_order  INT DEFAULT 0,
        added_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_album_item (album_id, file_id),
        INDEX idx_album (album_id),
        INDEX idx_file  (file_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"view_history": """
    CREATE TABLE IF NOT EXISTS view_history (
        id        INT AUTO_INCREMENT PRIMARY KEY,
        user_id   INT NOT NULL,
        file_id   INT NOT NULL,
        viewed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"file_reports": """
    CREATE TABLE IF NOT EXISTS file_reports (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        file_id    INT         NOT NULL,
        user_id    INT         NOT NULL,
        reason     VARCHAR(50) DEFAULT 'other',
        created_at TIMESTAMP   DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_report (file_id, user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

"gossips": """
    CREATE TABLE IF NOT EXISTS gossips (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        user_id    INT  NOT NULL,
        content    TEXT NOT NULL,
        like_count INT  DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_user (user_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

# ── ARTIST PROFILES ───────────────────────────────────────────────────────────
# Lightweight table for artist avatars/bios keyed by display name.
# Previously created lazily inside Lambda (caused implicit-commit 500s).
# Now created here at setup time so /artists never needs DDL at runtime.
"artist_profiles": """
    CREATE TABLE IF NOT EXISTS artist_profiles (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        name       VARCHAR(200) NOT NULL UNIQUE,
        avatar_key VARCHAR(700),
        bio        TEXT,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",

}

# Drop order respects FK dependencies
DROP_ORDER = [
    'artist_profiles',
    'file_reports','album_items','albums','playlist_items','playlists','view_history',
    'comment_likes','file_likes','post_likes','comments','subscriptions','friendships',
    'story_views','stories','sponsor_requests','broadcasts','notifications',
    'post_images','posts','ads','files','gossips','users',
]

def setup():
    try:
        conn = pymysql.connect(
            host=DB_HOST, user=DB_USER, password=DB_PASS, port=3306, charset='utf8mb4'
        )
        with conn.cursor() as c:
            c.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}`")
        conn.close()

        conn = pymysql.connect(
            host=DB_HOST, user=DB_USER, password=DB_PASS,
            db=DB_NAME, port=3306, charset='utf8mb4'
        )

        with conn.cursor() as c:
            c.execute("SET FOREIGN_KEY_CHECKS = 0")

            print("\n🗑️  Dropping existing tables (full reset)...")
            for tbl in DROP_ORDER:
                c.execute(f"DROP TABLE IF EXISTS `{tbl}`")
                print(f"  Dropped {tbl}")

            c.execute("SET FOREIGN_KEY_CHECKS = 1")

            print("\n📦 Creating tables...")
            for name, sql in TABLES.items():
                c.execute(sql)
                print(f"  ✅  {name}")

            print("\n👤 Seeding admin account...")
            admin_email = 'arovm.ltd@gmail.com'
            admin_pass  = os.environ.get('ADMIN_PASSWORD', '')
            if not admin_pass:
                print("❌  ADMIN_PASSWORD environment variable is not set.")
                print("    Export it before running setup_database.py:")
                print("      export ADMIN_PASSWORD='your-secure-password'")
                sys.exit(1)
            p_hash = hashlib.sha256(admin_pass.encode()).hexdigest()
            c.execute("""
                INSERT INTO users (name, email, password_hash, user_type, mobile, bio)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, ('Vicky Kumar', admin_email, p_hash, 'admin', '7667433654',
                  'Platform Administrator | Contact for sponsorships'))
            print(f"  ✅  Admin account created: {admin_email}")

        conn.commit()
        conn.close()

        print("\n" + "=" * 70)
        print("✅  DATABASE READY")
        print("=" * 70)
        print(f"  Tables created : {len(TABLES)}")
        print(f"  Admin account  : {admin_email} (password set via ADMIN_PASSWORD env var)")
        print()
        print("Dedicated `albums` table (music only):")
        print("  album_type → 'artist' | 'genre' | 'named' | 'user'")
        print("  Auto-created on music upload; shown on ArovmMusic.html")
        print()
        print("Dedicated `playlists` table (video only):")
        print("  Created from video upload form; shown on ArovmVideo.html + home page")
        print()
        print("NEW — Dedicated `ads` table:")
        print("  position_index → 1-25 grid slot (NULL = banner carousel only)")
        print("  source         → 'admin' or 'sponsor' (from approved request)")
        print("  file_id        → optional S3 file reference")
        print("  sponsor_request_id → links back to sponsor_requests row")
        print("  is_active      → soft toggle")
        print()
        print("🎯 Next: deploy lambda_handler.py → deploy admin-dashboard.html")

    except Exception as e:
        print(f"\n❌ Setup failed: {e}")
        import traceback; traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    setup()