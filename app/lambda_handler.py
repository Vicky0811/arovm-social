"""
ArovmV5 - Complete Lambda Handler
All features: auth, files, posts, notifications, broadcasts, sponsors, stories
"""
import json, pymysql, os, boto3, uuid, hashlib
from datetime import datetime, timedelta

s3 = boto3.client('s3', region_name=os.environ.get('REGION','us-east-1'),
                  config=boto3.session.Config(signature_version='s3v4'))
ses = boto3.client('ses', region_name=os.environ.get('REGION','us-east-1'))
S3_BUCKET = os.environ.get('S3_BUCKET','')

def db():
    # Accept both DB_PASSWORD (new deploys) and DB_PASS (legacy env var name).
    # This was the #1 cause of 500s: old Lambda had DB_PASS set but code read DB_PASSWORD.
    password = os.environ.get('DB_PASSWORD') or os.environ.get('DB_PASS', '')
    return pymysql.connect(
        host=os.environ['DB_HOST'], database=os.environ['DB_NAME'],
        user=os.environ['DB_USER'], password=password,
        port=3306, charset='utf8mb4', cursorclass=pymysql.cursors.DictCursor, connect_timeout=10
    )

H = {'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'Content-Type',
     'Access-Control-Allow-Methods':'GET,POST,PUT,DELETE,OPTIONS'}
def R(s,b): return {'statusCode':s,'headers':H,'body':json.dumps(b,default=str)}

def signed(key):
    """Return a 7-day presigned GET URL for an S3 object.
    Works whether the bucket is public or private.
    Absolute URLs (YouTube, Vimeo, http://) are passed through unchanged.
    """
    if not key or not str(key).strip(): return None
    key = str(key).strip()
    if key.startswith('http://') or key.startswith('https://'): return key
    try:
        return s3.generate_presigned_url(
            'get_object',
            Params={'Bucket': S3_BUCKET, 'Key': key},
            ExpiresIn=604800  # 7 days
        )
    except Exception:
        # Fallback: direct public URL (works if bucket has public-read policy)
        region = os.environ.get('REGION', 'us-east-1')
        return f'https://{S3_BUCKET}.s3.{region}.amazonaws.com/{key}'

def lambda_handler(event, context):
    path = event.get('path','')
    method = event.get('httpMethod','GET')
    body = json.loads(event.get('body') or '{}')
    qp = event.get('queryStringParameters') or {}
    
    try:
        if method == 'OPTIONS': return R(200, {})
        
        # AUTH
        if '/auth/register' in path: return register(body)
        if '/auth/login' in path: return login(body)
        if '/auth/profile' in path and method == 'PUT': return update_profile(body)
        if '/auth/avatar' in path: return upload_avatar(body)
        if '/auth/theme' in path: return update_theme(body)
        
        # FILES
        if '/files/upload-resource' in path: return upload_journal_resource(body)
        if '/files/upload' in path: return upload_file(body)
        if '/files/' in path and '/view' in path: return view_file(path.split('/files/')[1].split('/')[0])
        if '/files/' in path and '/like' in path: return like_file(path.split('/files/')[1].split('/')[0], body)
        if '/files/' in path and '/report' in path: return report_file({**body, 'file_id': path.split('/files/')[1].split('/')[0]})
        if '/files/' in path and '/delete' in path: return delete_file(path.split('/files/')[1].split('/')[0], body, qp)
        if '/files/' in path and method == 'GET': return get_file(path.split('/files/')[1].split('/')[0])
        if '/files/' in path and method == 'DELETE': return delete_file(path.split('/files/')[1].split('/')[0], body, qp)
        if '/files' in path and method == 'GET': return list_files(qp)
        
        # POSTS
        if '/posts' in path and method == 'POST': return create_post(body)
        if '/posts/' in path and '/like' in path: return like_post(path.split('/posts/')[1].split('/')[0], body)
        if '/posts' in path and method == 'GET': return list_posts(qp)
        
        # STORIES
        if '/stories/upload' in path: return upload_story(body)
        if '/stories/' in path and '/view' in path:
            return view_story(path.split('/stories/')[1].split('/')[0], body)
        if '/stories/' in path and method == 'GET':
            return get_story(path.split('/stories/')[1].split('/')[0], qp)
        if '/stories' in path and method == 'GET': return get_stories(qp)
        
        # NOTIFICATIONS
        if '/notifications/unread' in path: return get_unread_count(qp)
        if '/notifications' in path and method == 'GET': return get_notifications(qp)
        if '/notifications/' in path and '/read' in path: return mark_read(path.split('/notifications/')[1].split('/')[0])
        
        # BROADCAST
        if '/broadcast' in path: return broadcast(body)
        
        # SPONSOR
        if '/sponsor/request' in path: return sponsor_request(body)
        if '/sponsor/requests' in path: return get_sponsor_requests(qp)
        if '/sponsor/approve' in path: return sponsor_approve(body)
        
        # FRIENDS
        if '/friends/request' in path: return friend_request(body)
        if '/friends/accept' in path: return friend_accept(body)
        if '/friends' in path and method == 'GET': return list_friends(qp)
        
        # SUBSCRIPTIONS
        if '/subscribe' in path: return subscribe(body)
        if '/unsubscribe' in path: return unsubscribe(body)
        if '/subscriptions/check' in path: return check_subscription(qp)
        if '/subscriptions' in path: return get_subscriptions(qp)
        
        # PLAYLISTS  (order matters: specific routes before generic ones)
        if '/playlists/' in path and '/add' in path: return add_to_playlist(path.split('/playlists/')[1].split('/')[0], body)
        if '/playlists' in path and method == 'POST': return create_playlist(body)
        if '/playlists/' in path and method == 'GET':
            seg = path.split('/playlists/')[1].split('/')[0]
            if seg and seg != 'public':
                return get_playlist_detail(seg)
        if '/playlists' in path and method == 'GET': return list_playlists(qp)

        # ALBUMS (music only — separate from video playlists)
        if '/albums/' in path and '/add' in path: return add_to_album(path.split('/albums/')[1].split('/')[0], body)
        if '/albums' in path and method == 'POST': return create_album(body)
        if '/albums/' in path and method == 'DELETE': return delete_album(path.split('/albums/')[1].split('/')[0], body)
        if '/albums/' in path and method == 'GET':
            seg = path.split('/albums/')[1].split('/')[0]
            if seg and seg != 'public':
                return get_album_detail(seg)
        if '/albums' in path and method == 'GET': return list_albums(qp)

        # ARTISTS (music — returns distinct artist names + stats from files table)
        if '/artists/' in path and '/avatar' in path: return artist_avatar(body)
        if '/artists' in path and method == 'GET': return list_artists(qp)
        
        # HISTORY
        if '/history' in path and method == 'POST': return add_to_history(body)
        if '/history' in path and method == 'GET': return get_history(qp)
        
        # RECOMMENDATIONS
        if '/recommendations' in path: return get_recommendations(qp)

        # SEARCH
        if '/search' in path: return search(qp)
        
        # ADMIN
        if '/admin/stats' in path: return admin_stats()
        if '/admin/delete' in path: return admin_delete(body)
        if '/admin/users' in path: return admin_users()

        # ADS
        if '/admin/ads/create' in path: return admin_create_ad(body)
        if '/admin/ads/positions' in path: return admin_save_ad_positions(body)
        if '/admin/ads/toggle' in path: return admin_toggle_ad(body)
        if '/admin/ads/delete' in path: return admin_delete_ad(body)
        if '/admin/ads' in path and method == 'GET': return admin_get_ads()
        if '/ads' in path and method == 'GET': return list_ads()

        # SPONSOR ALIAS (for notification links)
        if '/admin/sponsors' in path and method == 'GET': return get_sponsor_requests(qp)
        
        # DEBUG — tests DB connection, returns real error message
        if '/debug' in path:
            try:
                conn = db()
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) as n FROM files")
                    row = cur.fetchone()
                conn.close()
                return R(200, {'db': 'ok', 'file_count': row['n'], 'bucket': S3_BUCKET})
            except Exception as de:
                import traceback
                return R(200, {'db': 'ERROR', 'error': str(de), 'traceback': traceback.format_exc()})

        return R(404, {'message':'Not found'})
        
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        print("LAMBDA ERROR:", tb)   # goes to CloudWatch
        return R(500, {'message': str(e), 'traceback': tb})

# ============================================================================
# AUTH
# ============================================================================
def register(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO users (name, email, password_hash, user_type) VALUES (%s,%s,%s,%s)",
                     (b['name'], b['email'], hashlib.sha256(b['password'].encode()).hexdigest(),
                      'admin' if b['email']=='arovm.ltd@gmail.com' else b.get('user_type','user')))
        conn.commit()
        return R(201, {'message':'Registered'})
    except pymysql.err.IntegrityError:
        return R(409, {'message': 'Email already registered'})
    finally: conn.close()

def login(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT * FROM users WHERE email=%s AND password_hash=%s",
                     (b['email'], hashlib.sha256(b['password'].encode()).hexdigest()))
            user = c.fetchone()
            if user:
                user['avatar_url'] = signed(user.get('avatar_key'))
                user['cover_url'] = signed(user.get('cover_key'))
                return R(200, {'message':'Login successful', 'user':user})
            return R(401, {'message':'Invalid credentials'})
    finally: conn.close()

def update_profile(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE users SET name=%s, bio=%s, mobile=%s WHERE id=%s",
                     (b.get('name'), b.get('bio'), b.get('mobile'), b['user_id']))
        conn.commit()
        return R(200, {'message':'Updated'})
    finally: conn.close()

def upload_avatar(b):
    key = f"avatars/{b['user_id']}/{uuid.uuid4()}.jpg"
    url = s3.generate_presigned_url('put_object', Params={'Bucket':S3_BUCKET,'Key':key}, ExpiresIn=3600)
    
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE users SET avatar_key=%s WHERE id=%s", (key, b['user_id']))
        conn.commit()
        return R(200, {'upload_url':url})
    finally: conn.close()

def update_theme(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE users SET theme=%s WHERE id=%s", (b['theme'], b['user_id']))
        conn.commit()
        return R(200, {'message':'Theme updated'})
    finally: conn.close()

# ============================================================================
# FILES
# ============================================================================
def upload_file(b):
    ext = b.get('extension', 'mp4').lower()
    ext_map = {
        'mp4':'video/mp4','mov':'video/mp4','webm':'video/webm',
        'mp3':'audio/mpeg','wav':'audio/mpeg','aac':'audio/mpeg',
        'jpg':'image/jpeg','jpeg':'image/jpeg','png':'image/png','gif':'image/gif','webp':'image/webp',
        'pdf':'application/pdf','doc':'application/msword','docx':'application/msword',
        'html':'text/html','htm':'text/html',
    }
    file_type = ext_map.get(ext, b.get('file_type','video/mp4'))

    # Generate presigned thumbnail URL if caller has a thumbnail
    has_thumb = b.get('has_thumbnail', False)
    thumb_key = f"thumbnails/{uuid.uuid4()}.jpg" if has_thumb else None
    thumb_upload_url = s3.generate_presigned_url(
        'put_object', Params={'Bucket': S3_BUCKET, 'Key': thumb_key}, ExpiresIn=3600
    ) if thumb_key else None

    # External link (YouTube/Vimeo) — store URL directly, no S3 file upload needed
    external_url = b.get('file_url', '')
    if external_url:
        conn = db()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO files
                       (creator_id, title, description, s3_key, thumbnail_key,
                        file_type, genre, artist, tags, is_private, is_ad, duration)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (b['creator_id'], b['title'], b.get('description',''),
                     external_url, thumb_key, file_type,
                     b.get('genre'), b.get('artist'), b.get('tags',''),
                     b.get('is_private', False), b.get('is_ad', False), 0)
                )
                file_id = cur.lastrowid
                if b.get('request_sponsor'):
                    cur.execute("INSERT INTO sponsor_requests (creator_id, file_id, message) VALUES (%s,%s,%s)", (b['creator_id'], file_id, b.get('sponsor_message','')))
                    cur.execute("INSERT INTO notifications (user_id, title, message, link_url) SELECT id,'Sponsor Request',%s,'/admin/sponsors' FROM users WHERE user_type='admin'", (f'New request: {b["title"]}',))
            conn.commit()
            return R(200, {'file_id': file_id, 'upload_url': None, 'thumbnail_upload_url': thumb_upload_url})
        finally: conn.close()

    key = f"files/{uuid.uuid4()}.{ext}"
    url = s3.generate_presigned_url('put_object', Params={'Bucket':S3_BUCKET,'Key':key}, ExpiresIn=3600)

    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                INSERT INTO files
                (creator_id, title, description, s3_key, thumbnail_key,
                 file_type, genre, artist, tags, is_private, is_ad, duration)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, (b['creator_id'], b['title'], b.get('description',''), key, thumb_key,
                  file_type, b.get('genre'), b.get('artist'), b.get('tags',''),
                  b.get('is_private', False), b.get('is_ad', False), b.get('duration', 0)))
            file_id = c.lastrowid

            if b.get('request_sponsor'):
                c.execute("INSERT INTO sponsor_requests (creator_id, file_id, message) VALUES (%s,%s,%s)",
                         (b['creator_id'], file_id, b.get('sponsor_message', 'Please sponsor my content')))
                c.execute("""
                    INSERT INTO notifications (user_id, title, message, link_url)
                    SELECT id, 'Sponsor Request', %s, '/admin/sponsors'
                    FROM users WHERE user_type='admin'
                """, (f'New sponsor request for: {b["title"]}',))

        conn.commit()
        return R(200, {'upload_url': url, 'file_id': file_id, 'thumbnail_upload_url': thumb_upload_url})
    finally: conn.close()

def get_file(file_id):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT f.*, u.name as creator_name, u.avatar_key FROM files f JOIN users u ON f.creator_id=u.id WHERE f.id=%s", (file_id,))
            f = c.fetchone()
            if f:
                sk = f.get('s3_key','')
                f['file_url'] = sk if (sk and sk.startswith('http')) else signed(sk)
                f['thumbnail_url'] = signed(f.get('thumbnail_key'))
                f['creator_avatar_url'] = signed(f.get('avatar_key'))
                return R(200, {'file':f})
            return R(404, {'message':'Not found'})
    finally: conn.close()

def upload_journal_resource(b):
    """POST /files/upload-resource
    Returns a presigned PUT URL for a journal companion HTML/asset file,
    plus the public GET URL to embed in the journal HTML.
    """
    creator_id   = b.get('creator_id') or 'anon'
    raw_name     = (b.get('filename') or 'resource.html')
    filename     = raw_name.replace('..', '').replace('/', '_').replace('\\', '_').strip() or 'resource.html'
    ext          = filename.rsplit('.', 1)[-1].lower() if '.' in filename else 'html'
    key          = f"journal-resources/{creator_id}/{uuid.uuid4()}/{filename}"
    ct_map       = {
        'html':'text/html','htm':'text/html','js':'text/javascript',
        'css':'text/css','json':'application/json','svg':'image/svg+xml',
        'png':'image/png','jpg':'image/jpeg','jpeg':'image/jpeg',
        'gif':'image/gif','webp':'image/webp','mp4':'video/mp4',
    }
    content_type = ct_map.get(ext, 'application/octet-stream')
    upload_url   = s3.generate_presigned_url(
        'put_object',
        Params={'Bucket': S3_BUCKET, 'Key': key, 'ContentType': content_type},
        ExpiresIn=3600
    )
    file_url = s3.generate_presigned_url(
        'get_object', Params={'Bucket': S3_BUCKET, 'Key': key}, ExpiresIn=604800
    )
    return R(200, {'upload_url': upload_url, 'file_url': file_url, 'key': key})

def delete_file(file_id, b, qp=None):
    # user_id may arrive in body (POST-style) OR query string (DELETE requests
    # — some proxies/API GW strip the body from DELETE).
    qp = qp or {}
    user_id = b.get('user_id') or qp.get('user_id')
    if not user_id:
        return R(400, {'message': 'user_id required'})
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT creator_id, s3_key, thumbnail_key FROM files WHERE id=%s", (file_id,))
            f = c.fetchone()
            if not f: return R(404, {'message':'Not found'})

            c.execute("SELECT user_type FROM users WHERE id=%s", (user_id,))
            user = c.fetchone()
            if not user: return R(403, {'message':'Forbidden'})
            if str(f['creator_id']) != str(user_id) and user['user_type'] != 'admin':
                return R(403, {'message':'Forbidden'})

            try: s3.delete_object(Bucket=S3_BUCKET, Key=f['s3_key'])
            except: pass

            # Also delete thumbnail if present
            thumb = f.get('thumbnail_key')
            if thumb:
                try: s3.delete_object(Bucket=S3_BUCKET, Key=thumb)
                except: pass

            c.execute("DELETE FROM files WHERE id=%s", (file_id,))
        conn.commit()
        return R(200, {'message':'Deleted'})
    finally: conn.close()

def like_file(file_id, b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT id FROM file_likes WHERE user_id=%s AND file_id=%s", (b['user_id'], file_id))
            if c.fetchone():
                c.execute("DELETE FROM file_likes WHERE user_id=%s AND file_id=%s", (b['user_id'], file_id))
                c.execute("UPDATE files SET like_count=GREATEST(like_count-1,0) WHERE id=%s", (file_id,))
                liked = False
            else:
                c.execute("INSERT INTO file_likes (user_id, file_id) VALUES (%s,%s)", (b['user_id'], file_id))
                c.execute("UPDATE files SET like_count=like_count+1 WHERE id=%s", (file_id,))
                liked = True
        conn.commit()
        return R(200, {'liked':liked})
    finally: conn.close()

def list_files(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            filters = ["f.is_ad = FALSE", "f.is_private = FALSE"]  # never show private or ad files
            params = []

            # Filter by type / special
            if qp.get('filter') == 'video':
                filters.append("f.file_type LIKE 'video/%%'")
            elif qp.get('filter') == 'audio':
                filters.append("f.file_type LIKE 'audio/%%'")
            elif qp.get('filter') == 'image':
                filters.append("f.file_type LIKE 'image/%%'")
            elif qp.get('filter') == 'journal':
                filters.append("f.file_type IN ('application/pdf','application/msword','text/html')")
            elif qp.get('filter') == 'sponsored':
                filters.append("f.is_sponsored = TRUE")

            # Genre filter (video genres + music genres)
            if qp.get('genre'):
                filters.append("f.genre = %s")
                params.append(qp['genre'])

            # Duration filter
            if qp.get('duration') == 'short':
                filters.append("f.duration < 300")
            elif qp.get('duration') == 'long':
                filters.append("f.duration >= 300")

            # Tags
            if qp.get('tags'):
                filters.append("f.tags LIKE %s")
                params.append(f"%{qp['tags']}%")

            # Creator filter
            if qp.get('creator_id'):
                filters.append("f.creator_id = %s")
                params.append(qp['creator_id'])

            # creator_ids=1,2,3  (comma-separated list — used by home page following feed)
            if qp.get('creator_ids'):
                ids = [i.strip() for i in str(qp['creator_ids']).split(',') if i.strip().isdigit()]
                if ids:
                    fmt = ','.join(['%s'] * len(ids))
                    filters.append(f"f.creator_id IN ({fmt})")
                    params.extend(ids)

            # following=true  — only files from creators the user subscribes to
            if qp.get('following') == 'true' and qp.get('user_id'):
                filters.append("""f.creator_id IN (
                    SELECT creator_id FROM subscriptions WHERE user_id = %s
                )""")
                params.append(qp['user_id'])

            where = f"WHERE {' AND '.join(filters)}"

            # Order
            order = "f.created_at DESC"
            if qp.get('sort') == 'trending':
                order = "f.view_count DESC"
            elif qp.get('sort') == 'liked':
                order = "f.like_count DESC"

            limit  = int(qp.get('limit', 50))
            offset = int(qp.get('offset', 0))
            c.execute(f"""
                SELECT f.*, u.name as creator_name, u.avatar_key FROM files f
                JOIN users u ON f.creator_id = u.id
                {where}
                ORDER BY {order}
                LIMIT %s OFFSET %s
            """, params + [limit, offset])
            files = c.fetchall()

            for f in files:
                sk = f.get('s3_key', '')
                f['file_url']      = sk if (sk and sk.startswith('http')) else signed(sk)
                f['thumbnail_url'] = signed(f.get('thumbnail_key'))
                f['creator_avatar_url'] = signed(f.get('avatar_key'))

            return R(200, {'files': files})
    finally: conn.close()

# ============================================================================
# POSTS
# ============================================================================
def create_post(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO posts (user_id, caption) VALUES (%s,%s)", (b['user_id'], b.get('caption','')))
            post_id = c.lastrowid
            
            # Generate upload URLs for images
            image_count = b.get('image_count', 1)
            urls = []
            for i in range(min(image_count, 10)):
                key = f"posts/{uuid.uuid4()}.jpg"
                url = s3.generate_presigned_url('put_object', Params={'Bucket':S3_BUCKET,'Key':key}, ExpiresIn=3600)
                urls.append(url)
                c.execute("INSERT INTO post_images (post_id, image_key, image_order) VALUES (%s,%s,%s)", (post_id, key, i))
        
        conn.commit()
        return R(201, {'post_id':post_id, 'upload_urls':urls})
    finally: conn.close()

def list_posts(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            limit = int(qp.get('limit', 50))
            offset = int(qp.get('offset', 0))
            c.execute("""
                SELECT p.*, u.name as user_name, u.avatar_key FROM posts p
                JOIN users u ON p.user_id=u.id
                ORDER BY p.like_count DESC, p.created_at DESC LIMIT %s OFFSET %s
            """, (limit, offset))
            posts = c.fetchall()
            
            for p in posts:
                c.execute("SELECT image_key FROM post_images WHERE post_id=%s ORDER BY image_order", (p['id'],))
                p['images'] = [signed(img['image_key']) for img in c.fetchall()]
                p['user_avatar_url'] = signed(p.get('avatar_key'))
            
            return R(200, {'posts':posts})
    finally: conn.close()

def like_post(post_id, b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT id FROM post_likes WHERE user_id=%s AND post_id=%s", (b['user_id'], post_id))
            if c.fetchone():
                c.execute("DELETE FROM post_likes WHERE user_id=%s AND post_id=%s", (b['user_id'], post_id))
                c.execute("UPDATE posts SET like_count=GREATEST(like_count-1,0) WHERE id=%s", (post_id,))
                liked = False
            else:
                c.execute("INSERT INTO post_likes (user_id, post_id) VALUES (%s,%s)", (b['user_id'], post_id))
                c.execute("UPDATE posts SET like_count=like_count+1 WHERE id=%s", (post_id,))
                liked = True
        conn.commit()
        return R(200, {'liked':liked})
    finally: conn.close()


# ============================================================================
# REPORTS
# ============================================================================
def report_file(b):
    file_id = b.get('file_id')
    user_id = b.get('user_id')
    reason  = b.get('reason', 'other')
    conn = db()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM file_reports WHERE file_id=%s AND user_id=%s", (file_id, user_id))
            if cur.fetchone():
                return R(400, {'message': 'Already reported'})
            cur.execute("INSERT INTO file_reports (file_id, user_id, reason) VALUES (%s,%s,%s)", (file_id, user_id, reason))
            cur.execute("SELECT COUNT(*) as cnt FROM file_reports WHERE file_id=%s", (file_id,))
            cnt = cur.fetchone()['cnt']
            cur.execute("SELECT creator_id, title FROM files WHERE id=%s", (file_id,))
            frow = cur.fetchone()
            if frow:
                owner_id = frow['creator_id']
                title = frow['title']
                cur.execute(
                    "INSERT INTO notifications (user_id, title, message, link_url) VALUES (%s,'Report Notice',CONCAT('Your content has been reported for: ',%s,'. Please review.'),CONCAT('/files/',%s))",
                    (owner_id, reason, str(file_id))
                )
                if cnt >= 5:
                    cur.execute(
                        "INSERT INTO notifications (user_id, title, message, link_url) SELECT id,'Content Flagged','Content has 5+ reports and needs admin review.',CONCAT('/files/',%s) FROM users WHERE user_type='admin'",
                        (str(file_id),)
                    )
        conn.commit()
        return R(200, {'message': 'Reported', 'total_reports': cnt})
    finally: conn.close()

# ============================================================================
# STORIES
# ============================================================================
def upload_story(b):
    key = f"stories/{uuid.uuid4()}.{b.get('extension','jpg')}"
    url = s3.generate_presigned_url('put_object', Params={'Bucket':S3_BUCKET,'Key':key}, ExpiresIn=3600)
    
    conn = db()
    try:
        with conn.cursor() as c:
            expires = datetime.now() + timedelta(hours=24)
            c.execute("""
                INSERT INTO stories (user_id, media_key, media_type, caption, is_public, expires_at)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (b['user_id'], key, b.get('media_type','image'), b.get('caption',''), b.get('is_public', True), expires))
            story_id = c.lastrowid
        conn.commit()
        return R(200, {'upload_url':url, 'story_id':story_id})
    finally: conn.close()

def get_stories(qp):
    """GET /stories — returns all active (non-expired) public stories.
    If user_id is supplied, also includes that user's own private stories
    and annotates each story with viewed_by_me.
    Works for guests (no user_id) — returns public stories only.
    """
    conn = db()
    try:
        user_id = qp.get('user_id')   # may be None for guests
        with conn.cursor() as c:
            if user_id:
                c.execute("""
                    SELECT s.*, u.name as user_name, u.avatar_key,
                           EXISTS(SELECT 1 FROM story_views WHERE story_id=s.id AND viewer_id=%s) as viewed_by_me
                    FROM stories s
                    JOIN users u ON s.user_id=u.id
                    WHERE s.expires_at > NOW() AND (s.is_public=TRUE OR s.user_id=%s)
                    ORDER BY s.created_at DESC
                """, (user_id, user_id))
            else:
                c.execute("""
                    SELECT s.*, u.name as user_name, u.avatar_key,
                           0 as viewed_by_me
                    FROM stories s
                    JOIN users u ON s.user_id=u.id
                    WHERE s.expires_at > NOW() AND s.is_public=TRUE
                    ORDER BY s.created_at DESC
                """)
            stories = c.fetchall()

            for s in stories:
                s['media_url'] = signed(s.get('media_key'))
                s['user_avatar_url'] = signed(s.get('avatar_key'))

            return R(200, {'stories': stories})
    finally: conn.close()


def get_story(story_id, qp=None):
    """GET /stories/{id} — fetch a single story by ID."""
    qp = qp or {}
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT s.*, u.name as user_name, u.avatar_key
                FROM stories s
                JOIN users u ON s.user_id = u.id
                WHERE s.id = %s AND s.expires_at > NOW()
            """, (story_id,))
            story = c.fetchone()
            if not story:
                return R(404, {'message': 'Story not found or expired'})
            story['media_url']      = signed(story.get('media_key'))
            story['user_avatar_url'] = signed(story.get('avatar_key'))
            return R(200, {'story': story})
    finally: conn.close()

def view_story(story_id, b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT IGNORE INTO story_views (story_id, viewer_id) VALUES (%s,%s)", (story_id, b['user_id']))
            c.execute("UPDATE stories SET view_count=view_count+1 WHERE id=%s", (story_id,))
        conn.commit()
        return R(200, {'message':'Viewed'})
    finally: conn.close()

# ============================================================================
# NOTIFICATIONS
# ============================================================================
def get_unread_count(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT COUNT(*) as count FROM notifications WHERE user_id=%s AND is_read=FALSE", (qp['user_id'],))
            count = c.fetchone()['count']
            return R(200, {'unread_count':count})
    finally: conn.close()

def get_notifications(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT * FROM notifications 
                WHERE user_id=%s 
                ORDER BY created_at DESC 
                LIMIT 50
            """, (qp['user_id'],))
            notifications = c.fetchall()
            return R(200, {'notifications':notifications})
    finally: conn.close()

def mark_read(notif_id):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE notifications SET is_read=TRUE WHERE id=%s", (notif_id,))
        conn.commit()
        return R(200, {'message':'Marked read'})
    finally: conn.close()

# ============================================================================
# BROADCAST
# ============================================================================
def broadcast(b):
    conn = db()
    try:
        with conn.cursor() as c:
            # Verify admin
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            _admin_row = c.fetchone()
            if not _admin_row or _admin_row['user_type'] != 'admin':
                return R(403, {'message':'Admin only'})

            # Save broadcast
            c.execute("INSERT INTO broadcasts (admin_id, title, message) VALUES (%s,%s,%s)",
                     (b['admin_id'], b['title'], b['message']))
            
            # Send to all users
            c.execute("SELECT id FROM users")
            users = c.fetchall()
            for user in users:
                c.execute("""
                    INSERT INTO notifications (user_id, title, message)
                    VALUES (%s,%s,%s)
                """, (user['id'], b['title'], b['message']))
                
            # Send email in batches of 50 (SES hard limit per send_email call)
            try:
                c.execute("SELECT email FROM users")
                emails = [u['email'] for u in c.fetchall()]
                for i in range(0, max(len(emails), 1), 50):
                    batch = emails[i:i + 50]
                    if not batch:
                        break
                    ses.send_email(
                        Source='noreply@arovm.com',
                        Destination={'ToAddresses': batch},
                        Message={
                            'Subject': {'Data': b['title']},
                            'Body': {'Text': {'Data': b['message']}}
                        }
                    )
            except Exception:
                pass  # SES may not be configured
        
        conn.commit()
        return R(200, {'message':'Broadcast sent'})
    finally: conn.close()

# ============================================================================
# SPONSOR
# ============================================================================
def sponsor_request(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO sponsor_requests (creator_id, file_id, message) VALUES (%s,%s,%s)",
                     (b['creator_id'], b.get('file_id'), b.get('message', 'Please sponsor my content')))
            
            # Notify admin
            c.execute("""
                INSERT INTO notifications (user_id, title, message, link_url)
                SELECT id, 'Sponsor Request', %s, '/admin/sponsors'
                FROM users WHERE user_type='admin'
            """, (f'New sponsor request from creator #{b["creator_id"]}',))
        conn.commit()
        return R(200, {'message':'Request submitted'})
    finally: conn.close()

def get_sponsor_requests(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT sr.*, u.name as creator_name, u.email as creator_email, f.title as file_title
                FROM sponsor_requests sr
                JOIN users u ON sr.creator_id=u.id
                LEFT JOIN files f ON sr.file_id=f.id
                WHERE sr.status='pending'
                ORDER BY sr.created_at DESC
            """)
            requests = c.fetchall()
            return R(200, {'requests':requests})
    finally: conn.close()

def sponsor_approve(b):
    conn = db()
    try:
        with conn.cursor() as c:
            # Verify admin
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})

            status = 'approved' if b.get('approved') else 'rejected'
            c.execute("UPDATE sponsor_requests SET status=%s, admin_notes=%s WHERE id=%s",
                     (status, b.get('notes', ''), b['request_id']))

            if b.get('approved'):
                # Mark file as sponsored in files table
                c.execute("""
                    UPDATE files SET is_sponsored=TRUE
                    WHERE id = (SELECT file_id FROM sponsor_requests WHERE id=%s)
                """, (b['request_id'],))

                # Insert into dedicated ads table
                c.execute("""
                    SELECT sr.creator_id, sr.file_id, f.title, f.description,
                           f.thumbnail_key, f.external_url
                    FROM sponsor_requests sr
                    LEFT JOIN files f ON sr.file_id = f.id
                    WHERE sr.id = %s
                """, (b['request_id'],))
                sr = c.fetchone()
                if sr:
                    c.execute("""
                        INSERT INTO ads
                        (title, description, thumbnail_key, external_url, file_id,
                         sponsor_request_id, source, position_index, is_active, created_by)
                        VALUES (%s,%s,%s,%s,%s,%s,'sponsor',NULL,TRUE,%s)
                    """, (
                        sr['title'] or 'Sponsored Content',
                        sr['description'],
                        sr['thumbnail_key'],
                        sr['external_url'],
                        sr['file_id'],
                        b['request_id'],
                        b['admin_id']
                    ))

            # Notify creator — use CONCAT() not || (MySQL syntax)
            c.execute("""
                INSERT INTO notifications (user_id, title, message)
                SELECT creator_id,
                       CONCAT('Sponsor Request ', %s),
                       %s
                FROM sponsor_requests WHERE id = %s
            """, (
                status.title(),
                b.get('notes', f'Your sponsor request has been {status}'),
                b['request_id']
            ))

        conn.commit()
        return R(200, {'message': f'Request {status}'})
    finally: conn.close()

# ============================================================================
# FRIENDS
# ============================================================================
def friend_request(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO friendships (user_id, friend_id, status) VALUES (%s,%s,'pending')",
                     (b['user_id'], b['friend_id']))
            # Notify
            c.execute("""
                INSERT INTO notifications (user_id, title, message, link_url)
                VALUES (%s, 'Friend Request', %s, %s)
            """, (b['friend_id'], f'{b.get("user_name","Someone")} sent you a friend request', f'/profile/{b["user_id"]}'))
        conn.commit()
        return R(200, {'message':'Request sent'})
    finally: conn.close()

def friend_accept(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE friendships SET status='accepted' WHERE user_id=%s AND friend_id=%s",
                     (b['friend_id'], b['user_id']))
            c.execute("UPDATE users SET friend_count=friend_count+1 WHERE id IN (%s,%s)", (b['user_id'], b['friend_id']))
            # Notify
            c.execute("""
                INSERT INTO notifications (user_id, title, message, link_url)
                VALUES (%s, 'Friend Request Accepted', %s, %s)
            """, (b['friend_id'], f'{b.get("user_name","Someone")} accepted your friend request', f'/profile/{b["user_id"]}'))
        conn.commit()
        return R(200, {'message':'Accepted'})
    finally: conn.close()

def list_friends(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT u.* FROM friendships f
                JOIN users u ON (CASE WHEN f.user_id=%s THEN f.friend_id ELSE f.user_id END)=u.id
                WHERE (f.user_id=%s OR f.friend_id=%s) AND f.status='accepted'
            """, (qp['user_id'], qp['user_id'], qp['user_id']))
            friends = c.fetchall()
            for f in friends:
                f['avatar_url'] = signed(f.get('avatar_key'))
            return R(200, {'friends':friends})
    finally: conn.close()

# ============================================================================
# SUBSCRIPTIONS
# ============================================================================
def subscribe(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT IGNORE INTO subscriptions (user_id, creator_id) VALUES (%s,%s)",
                     (b['user_id'], b['creator_id']))
            # Only increment when a new row was actually inserted (not a duplicate)
            if c.rowcount > 0:
                c.execute("UPDATE users SET subscriber_count=subscriber_count+1 WHERE id=%s", (b['creator_id'],))
        conn.commit()
        return R(200, {'message':'Subscribed'})
    finally: conn.close()

def unsubscribe(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("DELETE FROM subscriptions WHERE user_id=%s AND creator_id=%s",
                     (b['user_id'], b['creator_id']))
            c.execute("UPDATE users SET subscriber_count=GREATEST(subscriber_count-1,0) WHERE id=%s", (b['creator_id'],))
        conn.commit()
        return R(200, {'message':'Unsubscribed'})
    finally: conn.close()

def get_subscriptions(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT u.* FROM subscriptions s
                JOIN users u ON s.creator_id=u.id
                WHERE s.user_id=%s
            """, (qp['user_id'],))
            subscriptions = c.fetchall()
            for s in subscriptions:
                s['avatar_url'] = signed(s.get('avatar_key'))
            return R(200, {'subscriptions':subscriptions})
    finally: conn.close()

def check_subscription(qp):
    """GET /subscriptions/check?user_id=X&creator_id=Y"""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT id FROM subscriptions WHERE user_id=%s AND creator_id=%s",
                      (qp.get('user_id'), qp.get('creator_id')))
            return R(200, {'subscribed': bool(c.fetchone())})
    finally: conn.close()

# ============================================================================
# PLAYLISTS
# ============================================================================
def create_playlist(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO playlists (creator_id, name, description, is_public) VALUES (%s,%s,%s,%s)",
                     (b['creator_id'], b['name'], b.get('description',''), b.get('is_public', True)))
            playlist_id = c.lastrowid
        conn.commit()
        return R(201, {'playlist_id':playlist_id})
    finally: conn.close()

def list_playlists(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            if qp.get('creator_id'):
                c.execute("SELECT * FROM playlists WHERE creator_id=%s ORDER BY created_at DESC", (qp['creator_id'],))
            else:
                c.execute("SELECT * FROM playlists WHERE is_public=TRUE ORDER BY created_at DESC LIMIT 50")
            playlists = c.fetchall()
            return R(200, {'playlists':playlists})
    finally: conn.close()

def get_playlist_detail(playlist_id):
    """GET /playlists/<id> — returns playlist metadata + its files"""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT p.*, u.name AS creator_name FROM playlists p JOIN users u ON p.creator_id=u.id WHERE p.id=%s", (playlist_id,))
            pl = c.fetchone()
            if not pl:
                return R(404, {'message': 'Playlist not found'})
            c.execute("""
                SELECT f.*, u.name AS creator_name, u.avatar_key
                FROM playlist_items pi
                JOIN files f ON pi.file_id = f.id
                JOIN users u ON f.creator_id = u.id
                WHERE pi.playlist_id = %s
                ORDER BY pi.item_order, pi.id
            """, (playlist_id,))
            files = c.fetchall()
            for f in files:
                sk = f.get('s3_key', '')
                f['file_url']      = sk if (sk and sk.startswith('http')) else signed(sk)
                f['thumbnail_url'] = signed(f.get('thumbnail_key'))
                f['creator_avatar_url'] = signed(f.get('avatar_key'))
            pl['files'] = files
            return R(200, {'playlist': pl})
    finally: conn.close()

def add_to_playlist(playlist_id, b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT IGNORE INTO playlist_items (playlist_id, file_id, item_order) VALUES (%s,%s,0)",
                     (playlist_id, b['file_id']))
            if c.rowcount > 0:
                c.execute("UPDATE playlists SET file_count=file_count+1 WHERE id=%s", (playlist_id,))
        conn.commit()
        return R(200, {'message':'Added to playlist'})
    finally: conn.close()

# ============================================================================
# VIEW (increment view count — called from music/video players)
# ============================================================================
def view_file(file_id):
    """POST /files/<id>/view  — increments view_count, logs to view_history if user_id provided"""
    # Handled in a thin wrapper; body not strictly needed
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("UPDATE files SET view_count=view_count+1 WHERE id=%s", (file_id,))
        conn.commit()
        return R(200, {'message': 'Viewed'})
    finally: conn.close()

# ============================================================================
# ALBUMS  (music only — created automatically on music upload)
# ============================================================================
def create_album(b):
    """POST /albums — create or find existing album by (name, album_type, creator_id)"""
    conn = db()
    try:
        with conn.cursor() as c:
            name       = b.get('name', '').strip()
            album_type = b.get('album_type', 'named')
            genre      = b.get('genre', None)
            is_public  = b.get('is_public', True)
            creator_id = b.get('creator_id')

            if not name or not creator_id:
                return R(400, {'message': 'name and creator_id are required'})

            # Validate album_type against DB ENUM — reject anything not in the list
            VALID_TYPES = {'artist', 'genre', 'named', 'user'}
            if album_type not in VALID_TYPES:
                album_type = 'named'  # safe fallback instead of crashing

            # Return existing if same name + type + creator (idempotent)
            c.execute("""
                SELECT id FROM albums
                WHERE creator_id=%s AND LOWER(name)=LOWER(%s) AND album_type=%s
                LIMIT 1
            """, (creator_id, name, album_type))
            row = c.fetchone()
            if row:
                return R(200, {'album_id': row['id'], 'created': False})

            c.execute("""
                INSERT INTO albums (creator_id, name, description, album_type, genre, is_public)
                VALUES (%s,%s,%s,%s,%s,%s)
            """, (creator_id, name, b.get('description', ''), album_type, genre, is_public))
            album_id = c.lastrowid
        conn.commit()
        return R(201, {'album_id': album_id, 'created': True})
    finally: conn.close()

def list_albums(qp):
    """GET /albums — list albums; supports ?creator_id=, ?album_type=, ?genre=, ?is_public=true"""
    conn = db()
    try:
        with conn.cursor() as c:
            filters = []
            params  = []
            if qp.get('creator_id'):
                filters.append("a.creator_id = %s"); params.append(qp['creator_id'])
            if qp.get('album_type'):
                filters.append("a.album_type = %s"); params.append(qp['album_type'])
            if qp.get('genre'):
                filters.append("a.genre = %s"); params.append(qp['genre'])
            if qp.get('is_public') == 'true' or not filters:
                filters.append("a.is_public = TRUE")
            where = ('WHERE ' + ' AND '.join(filters)) if filters else ''
            c.execute(f"""
                SELECT a.*, u.name AS creator_name
                FROM albums a
                JOIN users u ON a.creator_id = u.id
                {where}
                ORDER BY a.track_count DESC, a.created_at DESC
                LIMIT 100
            """, params)
            albums = c.fetchall()
            # Attach first-4 thumbnails for the mosaic cover
            for al in albums:
                c.execute("""
                    SELECT f.thumbnail_key FROM album_items ai
                    JOIN files f ON ai.file_id = f.id
                    WHERE ai.album_id = %s AND f.thumbnail_key IS NOT NULL
                    ORDER BY ai.item_order, ai.id LIMIT 4
                """, (al['id'],))
                al['thumbnails'] = [signed(r['thumbnail_key']) for r in c.fetchall()]
            return R(200, {'albums': albums})
    finally: conn.close()

def get_album_detail(album_id):
    """GET /albums/<id> — returns album metadata + all its tracks"""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT a.*, u.name AS creator_name
                FROM albums a JOIN users u ON a.creator_id=u.id
                WHERE a.id=%s
            """, (album_id,))
            al = c.fetchone()
            if not al:
                return R(404, {'message': 'Album not found'})
            c.execute("""
                SELECT f.*, u.name AS creator_name, u.avatar_key
                FROM album_items ai
                JOIN files f  ON ai.file_id = f.id
                JOIN users u  ON f.creator_id = u.id
                WHERE ai.album_id = %s
                ORDER BY ai.item_order, ai.id
            """, (album_id,))
            files = c.fetchall()
            for f in files:
                sk = f.get('s3_key', '')
                f['file_url']           = sk if (sk and sk.startswith('http')) else signed(sk)
                f['thumbnail_url']      = signed(f.get('thumbnail_key'))
                f['creator_avatar_url'] = signed(f.get('avatar_key'))
            al['files'] = files
            return R(200, {'album': al})
    finally: conn.close()

def add_to_album(album_id, b):
    """POST /albums/<id>/add — add a file to an album"""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT IGNORE INTO album_items (album_id, file_id, item_order) VALUES (%s,%s,0)",
                     (album_id, b['file_id']))
            if c.rowcount > 0:
                c.execute("UPDATE albums SET track_count=track_count+1 WHERE id=%s", (album_id,))
        conn.commit()
        return R(200, {'message': 'Added to album'})
    finally: conn.close()

def delete_album(album_id, b):
    """DELETE /albums/<id> — delete album (only creator or admin)"""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT creator_id FROM albums WHERE id=%s", (album_id,))
            al = c.fetchone()
            if not al:
                return R(404, {'message': 'Album not found'})
            c.execute("SELECT user_type FROM users WHERE id=%s", (b.get('user_id'),))
            u = c.fetchone()
            if al['creator_id'] != b.get('user_id') and (not u or u['user_type'] != 'admin'):
                return R(403, {'message': 'Forbidden'})
            c.execute("DELETE FROM album_items WHERE album_id=%s", (album_id,))
            c.execute("DELETE FROM albums WHERE id=%s", (album_id,))
        conn.commit()
        return R(200, {'message': 'Album deleted'})
    finally: conn.close()

def list_artists(qp):
    """GET /artists — returns distinct artist names derived from audio files,
    with track_count, total_likes, total_views, latest upload.
    Optional: ?genre=bollywood to filter by genre."""
    conn = db()
    try:
        with conn.cursor() as c:
            genre_filter = ""
            params = []
            if qp.get('genre'):
                genre_filter = "AND f.genre = %s"
                params.append(qp['genre'])

            # Wrapped in subquery so outer WHERE can filter on alias 'name'
            # (MySQL 5.7 does not allow HAVING to reference SELECT aliases
            #  when they are complex expressions — subquery avoids this)
            # artist_profiles is created by setup_database.py — no DDL here.

            c.execute(f"""
                SELECT
                    s.name, s.track_count, s.total_likes, s.total_views, s.latest_upload,
                    ap.avatar_key, ap.bio
                FROM (
                    SELECT
                        COALESCE(NULLIF(TRIM(f.artist), ''), u.name) AS name,
                        COUNT(f.id)                      AS track_count,
                        COALESCE(SUM(f.like_count), 0)   AS total_likes,
                        COALESCE(SUM(f.view_count), 0)   AS total_views,
                        MAX(f.created_at)                AS latest_upload
                    FROM files f
                    JOIN users u ON f.creator_id = u.id
                    WHERE f.file_type LIKE 'audio/%%'
                      AND f.is_private = FALSE
                      AND f.is_ad = FALSE
                      {genre_filter}
                    GROUP BY COALESCE(NULLIF(TRIM(f.artist), ''), u.name)
                ) AS s
                LEFT JOIN artist_profiles ap ON LOWER(ap.name) = LOWER(s.name)
                WHERE s.name IS NOT NULL AND s.name != ''
                ORDER BY s.total_views DESC, s.total_likes DESC
                LIMIT 100
            """, params)
            artists = c.fetchall()
            for a in artists:
                a['avatar_url'] = signed(a.get('avatar_key'))
            return R(200, {'artists': artists})
    finally: conn.close()

def artist_avatar(b):
    """POST /artists/avatar — admin uploads a profile photo for an artist name.
    Stores the avatar_key in a lightweight artist_profiles table (auto-created).
    Falls back gracefully if table doesn't exist yet."""
    conn = db()
    try:
        with conn.cursor() as c:
            # Verify admin
            c.execute("SELECT user_type FROM users WHERE id=%s", (b.get('admin_id'),))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})

            artist_name = (b.get('artist_name') or '').strip()
            if not artist_name:
                return R(400, {'message': 'artist_name required'})

            key = f"artist-avatars/{uuid.uuid4()}.jpg"
            upload_url = s3.generate_presigned_url(
                'put_object', Params={'Bucket': S3_BUCKET, 'Key': key}, ExpiresIn=3600
            )

            # Persist artist record (table created by setup_database.py)
            try:
                c.execute("""
                    INSERT INTO artist_profiles (name, avatar_key)
                    VALUES (%s, %s)
                    ON DUPLICATE KEY UPDATE avatar_key = VALUES(avatar_key)
                """, (artist_name, key))
                conn.commit()
            except Exception as db_err:
                return R(500, {'message': f'DB error saving artist: {db_err}'})

            # Generate presigned GET URL so frontend can display image immediately
            try:
                avatar_url = s3.generate_presigned_url(
                    'get_object', Params={'Bucket': S3_BUCKET, 'Key': key}, ExpiresIn=604800
                )
            except Exception:
                avatar_url = signed(key)
            return R(200, {'upload_url': upload_url, 'avatar_key': key, 'avatar_url': avatar_url})
    finally: conn.close()

# ============================================================================
# HISTORY
# ============================================================================
def add_to_history(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("INSERT INTO view_history (user_id, file_id) VALUES (%s,%s)",
                     (b['user_id'], b['file_id']))
            # view_count is incremented by /files/<id>/view — do NOT also do it here
            # to avoid counting one play event twice.
        conn.commit()
        return R(200, {'message':'Added to history'})
    finally: conn.close()

def get_history(qp):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT f.*, u.name as creator_name FROM view_history vh
                JOIN files f ON vh.file_id=f.id
                JOIN users u ON f.creator_id=u.id
                WHERE vh.user_id=%s
                ORDER BY vh.viewed_at DESC
                LIMIT 50
            """, (qp['user_id'],))
            history = c.fetchall()
            for h in history:
                sk = h.get('s3_key', '')
                h['file_url'] = sk if (sk and sk.startswith('http')) else signed(sk)
                h['thumbnail_url'] = signed(h.get('thumbnail_key'))
            return R(200, {'history':history})
    finally: conn.close()

# ============================================================================
# RECOMMENDATIONS  (smart "Up Next" sidebar)
# Priority: playlist siblings → same genre → same creator → watch history
# ============================================================================
def get_recommendations(qp):
    file_id = qp.get('file_id')
    user_id = qp.get('user_id')
    if not file_id:
        return R(400, {'message': 'file_id required'})

    conn = db()
    try:
        with conn.cursor() as c:
            # ── 0. Load current file meta ────────────────────────────────
            c.execute("""
                SELECT id, creator_id, genre, artist, tags, title, file_type
                FROM files WHERE id = %s
            """, (file_id,))
            cur = c.fetchone()
            if not cur:
                return R(404, {'message': 'File not found'})

            genre      = cur.get('genre') or ''
            creator_id = cur.get('creator_id')
            file_type  = cur.get('file_type') or ''
            exclude_id = int(file_id)

            # Determine type filter so audio recommends audio, video recommends video
            if file_type.startswith('audio'):
                type_filter = "f.file_type LIKE 'audio/%%'"
            else:
                type_filter = "f.file_type LIKE 'video/%%'"

            result = {
                'playlist':  [],
                'genre':     [],
                'creator':   [],
                'history':   [],
            }

            # ── 1. PLAYLIST / ALBUM siblings ─────────────────────────────
            # Check both playlist_items (video) and album_items (audio)
            items_table = 'album_items' if file_type.startswith('audio') else 'playlist_items'
            parent_col  = 'album_id'    if file_type.startswith('audio') else 'playlist_id'
            c.execute(f"""
                SELECT DISTINCT pi2.file_id
                FROM {items_table} pi1
                JOIN {items_table} pi2
                  ON pi1.{parent_col} = pi2.{parent_col}
                 AND pi2.file_id != %s
                WHERE pi1.file_id = %s
                ORDER BY pi2.item_order
                LIMIT 12
            """, (exclude_id, exclude_id))
            playlist_ids = [r['file_id'] for r in c.fetchall()]

            if playlist_ids:
                fmt = ','.join(['%s'] * len(playlist_ids))
                c.execute(f"""
                    SELECT f.*, u.name AS creator_name, u.avatar_key
                    FROM files f
                    JOIN users u ON f.creator_id = u.id
                    WHERE f.id IN ({fmt}) AND f.is_private = FALSE
                    ORDER BY FIELD(f.id, {fmt})
                """, playlist_ids + playlist_ids)
                rows = c.fetchall()
                for r in rows:
                    sk = r.get('s3_key', '')
                    r['file_url']           = sk if (sk and sk.startswith('http')) else signed(sk)
                    r['thumbnail_url']      = signed(r.get('thumbnail_key'))
                    r['creator_avatar_url'] = signed(r.get('avatar_key'))
                result['playlist'] = rows

            # ── 2. SAME GENRE ─────────────────────────────────────────────
            if genre:
                c.execute(f"""
                    SELECT f.*, u.name AS creator_name, u.avatar_key
                    FROM files f
                    JOIN users u ON f.creator_id = u.id
                    WHERE f.genre = %s
                      AND f.id != %s
                      AND f.is_private = FALSE
                      AND {type_filter}
                    ORDER BY f.view_count DESC
                    LIMIT 10
                """, (genre, exclude_id))
                rows = c.fetchall()
                for r in rows:
                    sk = r.get('s3_key', '')
                    r['file_url']           = sk if (sk and sk.startswith('http')) else signed(sk)
                    r['thumbnail_url']      = signed(r.get('thumbnail_key'))
                    r['creator_avatar_url'] = signed(r.get('avatar_key'))
                result['genre'] = rows

            # ── 3. SAME CREATOR ───────────────────────────────────────────
            if creator_id:
                c.execute(f"""
                    SELECT f.*, u.name AS creator_name, u.avatar_key
                    FROM files f
                    JOIN users u ON f.creator_id = u.id
                    WHERE f.creator_id = %s
                      AND f.id != %s
                      AND f.is_private = FALSE
                      AND {type_filter}
                    ORDER BY f.created_at DESC
                    LIMIT 8
                """, (creator_id, exclude_id))
                rows = c.fetchall()
                for r in rows:
                    sk = r.get('s3_key', '')
                    r['file_url']           = sk if (sk and sk.startswith('http')) else signed(sk)
                    r['thumbnail_url']      = signed(r.get('thumbnail_key'))
                    r['creator_avatar_url'] = signed(r.get('avatar_key'))
                result['creator'] = rows

            # ── 4. WATCH/LISTEN HISTORY ───────────────────────────────────
            if user_id:
                c.execute(f"""
                    SELECT f.*, u.name AS creator_name, u.avatar_key,
                           MAX(vh.viewed_at) AS last_viewed
                    FROM view_history vh
                    JOIN files f ON vh.file_id = f.id
                    JOIN users u ON f.creator_id = u.id
                    WHERE vh.user_id = %s
                      AND vh.file_id != %s
                      AND f.is_private = FALSE
                      AND {type_filter}
                    GROUP BY f.id
                    ORDER BY last_viewed DESC
                    LIMIT 8
                """, (user_id, exclude_id))
                rows = c.fetchall()
                for r in rows:
                    sk = r.get('s3_key', '')
                    r['file_url']           = sk if (sk and sk.startswith('http')) else signed(sk)
                    r['thumbnail_url']      = signed(r.get('thumbnail_key'))
                    r['creator_avatar_url'] = signed(r.get('avatar_key'))
                result['history'] = rows

        return R(200, result)
    finally:
        conn.close()


# ============================================================================
# SEARCH
# ============================================================================
def search(qp):
    query = qp.get('q','').lower()
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT f.*, u.name as creator_name FROM files f
                JOIN users u ON f.creator_id=u.id
                WHERE LOWER(f.title) LIKE %s OR LOWER(f.description) LIKE %s OR LOWER(f.tags) LIKE %s
                ORDER BY f.view_count DESC
                LIMIT 50
            """, (f'%{query}%', f'%{query}%', f'%{query}%'))
            results = c.fetchall()
            for r in results:
                sk = r.get('s3_key', '')
                r['file_url'] = sk if (sk and sk.startswith('http')) else signed(sk)
                r['thumbnail_url'] = signed(r.get('thumbnail_key'))
            return R(200, {'results':results})
    finally: conn.close()

# ============================================================================
# ADMIN
# ============================================================================
def admin_stats():
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT COUNT(*) as total FROM users")
            users = c.fetchone()['total']
            c.execute("SELECT COUNT(*) as total FROM files")
            files = c.fetchone()['total']
            c.execute("SELECT COUNT(*) as total FROM posts")
            posts = c.fetchone()['total']
            c.execute("SELECT SUM(view_count) as total FROM files")
            views = c.fetchone()['total'] or 0
            return R(200, {'users':users, 'files':files, 'posts':posts, 'views':views})
    finally: conn.close()

def admin_delete(b):
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            _adm = c.fetchone()
            if not _adm or _adm['user_type'] != 'admin':
                return R(403, {'message':'Admin only'})
            
            if b['type'] == 'file':
                c.execute("DELETE FROM files WHERE id=%s", (b['id'],))
            elif b['type'] == 'post':
                c.execute("DELETE FROM posts WHERE id=%s", (b['id'],))
            elif b['type'] == 'user':
                c.execute("DELETE FROM users WHERE id=%s", (b['id'],))
        conn.commit()
        return R(200, {'message':'Deleted'})
    finally: conn.close()

def admin_users():
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT id, name, email, user_type, subscriber_count, friend_count, created_at FROM users ORDER BY created_at DESC LIMIT 100")
            users = c.fetchall()
            return R(200, {'users':users})
    finally: conn.close()


# ============================================================================
# ADS  (dedicated ads table)
# ============================================================================

def list_ads():
    """Public endpoint — returns active ads ordered by position_index for grid injection."""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT a.*,
                       f.s3_key AS file_s3_key,
                       f.file_type AS file_type
                FROM ads a
                LEFT JOIN files f ON a.file_id = f.id
                WHERE a.is_active = TRUE
                ORDER BY a.position_index ASC, a.created_at DESC
            """)
            ads = c.fetchall()
            for ad in ads:
                ad['thumbnail_url'] = signed(ad.get('thumbnail_key'))
                sk = ad.get('file_s3_key', '')
                ad['media_url'] = (sk if (sk and sk.startswith('http')) else signed(sk)) if sk else None
            return R(200, {'ads': ads})
    finally: conn.close()


def admin_get_ads():
    """Admin endpoint — returns ALL ads (active and inactive) with full detail."""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("""
                SELECT a.*,
                       f.title  AS file_title,
                       f.s3_key AS file_s3_key,
                       f.file_type,
                       u.name   AS created_by_name,
                       sr.message AS sponsor_message,
                       sr.creator_id AS sponsor_creator_id
                FROM ads a
                LEFT JOIN files       f  ON a.file_id = f.id
                LEFT JOIN users       u  ON a.created_by = u.id
                LEFT JOIN sponsor_requests sr ON a.sponsor_request_id = sr.id
                ORDER BY a.position_index ASC, a.created_at DESC
            """)
            ads = c.fetchall()
            for ad in ads:
                ad['thumbnail_url'] = signed(ad.get('thumbnail_key'))
                sk = ad.get('file_s3_key', '')
                ad['media_url'] = (sk if (sk and sk.startswith('http')) else signed(sk)) if sk else None
            return R(200, {'ads': ads})
    finally: conn.close()


def admin_create_ad(b):
    """Admin creates a new ad directly (not via sponsor flow)."""
    conn = db()
    try:
        with conn.cursor() as c:
            # Verify admin
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})

            title       = b.get('title', '').strip()
            if not title:
                return R(400, {'message': 'title is required'})

            brand       = b.get('brand', '')
            description = b.get('description', '')
            ext_url     = b.get('external_url', '')
            pos_idx     = b.get('position_index')  # 1-25 or None
            has_thumb   = b.get('has_thumbnail', False)
            has_file    = b.get('has_file', False)

            if pos_idx is not None:
                pos_idx = int(pos_idx)
                if not (1 <= pos_idx <= 25):
                    return R(400, {'message': 'position_index must be 1-25'})

            thumb_key        = None
            thumb_upload_url = None
            file_upload_url  = None
            file_key         = None

            if has_thumb:
                thumb_key = f"ad-thumbs/{uuid.uuid4()}.jpg"
                thumb_upload_url = s3.generate_presigned_url(
                    'put_object', Params={'Bucket': S3_BUCKET, 'Key': thumb_key}, ExpiresIn=3600
                )

            file_id = None
            if has_file:
                ext      = b.get('extension', 'mp4').lower()
                file_key = f"ads/{uuid.uuid4()}.{ext}"
                file_upload_url = s3.generate_presigned_url(
                    'put_object', Params={'Bucket': S3_BUCKET, 'Key': file_key}, ExpiresIn=3600
                )
                # Create a companion files row so media is accessible
                c.execute("""
                    INSERT INTO files
                    (creator_id, title, description, s3_key, thumbnail_key,
                     file_type, is_ad, is_private)
                    VALUES (%s,%s,%s,%s,%s,%s,TRUE,FALSE)
                """, (b['admin_id'], title, description, file_key, thumb_key,
                      b.get('file_type', 'video/mp4')))
                file_id = c.lastrowid

            # If position_index conflicts, clear the old occupant
            if pos_idx:
                c.execute("UPDATE ads SET position_index=NULL WHERE position_index=%s", (pos_idx,))

            c.execute("""
                INSERT INTO ads
                (title, brand, description, thumbnail_key, external_url,
                 file_id, source, position_index, is_active, created_by)
                VALUES (%s,%s,%s,%s,%s,%s,'admin',%s,TRUE,%s)
            """, (title, brand, description, thumb_key, ext_url,
                  file_id, pos_idx, b['admin_id']))
            ad_id = c.lastrowid

        conn.commit()
        return R(201, {
            'ad_id': ad_id,
            'thumbnail_upload_url': thumb_upload_url,
            'file_upload_url': file_upload_url,
            'message': 'Ad created'
        })
    finally: conn.close()


def admin_save_ad_positions(b):
    """
    Save position indices for multiple ads at once.
    Body: { admin_id, positions: [{ad_id, position_index}, ...] }
    position_index = null to clear a slot.
    Index must be unique 1-25.
    """
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})

            positions = b.get('positions', [])
            if not positions:
                return R(400, {'message': 'positions array required'})

            # Validate all indices first
            seen = set()
            for item in positions:
                idx = item.get('position_index')
                if idx is not None:
                    idx = int(idx)
                    if not (1 <= idx <= 25):
                        return R(400, {'message': f'position_index {idx} out of range 1-25'})
                    if idx in seen:
                        return R(400, {'message': f'Duplicate position_index {idx}'})
                    seen.add(idx)

            # Clear all positions for the affected ads first (avoid unique constraint conflicts)
            ad_ids = [int(item['ad_id']) for item in positions]
            fmt = ','.join(['%s'] * len(ad_ids))
            c.execute(f"UPDATE ads SET position_index=NULL WHERE id IN ({fmt})", ad_ids)

            # Also clear any existing occupants of the target slots
            if seen:
                fmt2 = ','.join(['%s'] * len(seen))
                c.execute(f"UPDATE ads SET position_index=NULL WHERE position_index IN ({fmt2})", list(seen))

            # Apply new positions
            for item in positions:
                idx = item.get('position_index')
                if idx is not None:
                    idx = int(idx)
                c.execute("UPDATE ads SET position_index=%s WHERE id=%s",
                         (idx, int(item['ad_id'])))

        conn.commit()
        return R(200, {'message': 'Positions saved'})
    finally: conn.close()


def admin_toggle_ad(b):
    """Toggle is_active for an ad."""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})
            c.execute("UPDATE ads SET is_active=%s WHERE id=%s",
                     (b.get('is_active', True), b['ad_id']))
        conn.commit()
        return R(200, {'message': 'Updated'})
    finally: conn.close()


def admin_delete_ad(b):
    """Delete an ad (and optionally its companion file entry)."""
    conn = db()
    try:
        with conn.cursor() as c:
            c.execute("SELECT user_type FROM users WHERE id=%s", (b['admin_id'],))
            row = c.fetchone()
            if not row or row['user_type'] != 'admin':
                return R(403, {'message': 'Admin only'})

            c.execute("SELECT file_id, thumbnail_key FROM ads WHERE id=%s", (b['ad_id'],))
            ad = c.fetchone()
            if not ad:
                return R(404, {'message': 'Ad not found'})

            # Delete S3 thumbnail if admin-owned
            if ad.get('thumbnail_key'):
                try: s3.delete_object(Bucket=S3_BUCKET, Key=ad['thumbnail_key'])
                except: pass

            c.execute("DELETE FROM ads WHERE id=%s", (b['ad_id'],))

        conn.commit()
        return R(200, {'message': 'Ad deleted'})
    finally: conn.close()