import requests  # Library untuk melakukan HTTP request ke website
from bs4 import BeautifulSoup  # Library untuk parsing/mengurai HTML
import redis  # Library untuk koneksi ke database Redis (caching)
import time  # Library untuk delay/jeda waktu
import re  # Library untuk regular expression (pattern matching teks)

# Koneksi ke Redis server lokal
# Redis digunakan untuk menyimpan hasil scraping agar tidak perlu mengambil data berulang kali
r = redis.Redis(host='localhost', port=6379, db=0)

def fetch_and_store(url, redis_key):
    """
    Fungsi untuk mengambil halaman web dan menyimpannya di Redis cache
    
    Parameter:
    - url: alamat website yang akan di-scrape
    - redis_key: kunci unik untuk menyimpan data di Redis
    
    Return: HTML content dari halaman web
    """
    # Cek apakah data sudah ada di cache Redis
    cached_html = r.get(redis_key)
    if cached_html:
        print("Loaded from Redis cache.")
        # Jika ada di cache, gunakan data dari cache (lebih cepat!)
        html = cached_html.decode('utf-8')
    else:
        print("Fetching from the web...")
        # Jika belum ada di cache, ambil dari internet
        # User-Agent diperlukan agar website tidak menolak request kita
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers)
        html = response.text
        # Simpan hasil ke Redis agar next time tidak perlu download lagi
        r.set(redis_key, html)
        print("Stored in Redis cache.")
        # Beri jeda 1 detik untuk menghormati server (tidak spam request)
        time.sleep(1)

    return html

def parse_top_anime(html):
    """
    Fungsi untuk mengurai/parsing data Top Anime dari MyAnimeList
    
    Parameter:
    - html: konten HTML dari halaman Top Anime
    
    Return: List berisi dictionary data anime (rank, title, score, info)
    """
    # Parse HTML menggunakan BeautifulSoup
    soup = BeautifulSoup(html, 'html.parser')
    
    anime_list = []  # List untuk menampung semua data anime
    
    # Cari semua item anime dalam ranking (setiap anime ada di tag <tr> dengan class 'ranking-list')
    ranking_items = soup.find_all('tr', class_='ranking-list')
    
    # Loop setiap item anime
    for item in ranking_items:
        try:
            # Ekstrak ranking/peringkat anime (contoh: #1, #2, dst)
            rank_td = item.find('td', class_='rank')
            rank = rank_td.find('span').get_text(strip=True) if rank_td else 'N/A'
            
            # Ekstrak judul anime
            title_link = item.find('h3', class_='anime_ranking_h3')
            if title_link:
                title = title_link.find('a').get_text(strip=True)
            else:
                title = 'N/A'
            
            # Ekstrak score/rating anime (contoh: 9.18)
            score_div = item.find('div', class_='score')
            score = score_div.find('span').get_text(strip=True) if score_div else 'N/A'
            
            # Ekstrak informasi tambahan (tipe anime, jumlah episode, tanggal tayang)
            info_div = item.find('div', class_='information')
            info = info_div.get_text(strip=True) if info_div else 'N/A'
            
                # Tambahkan data anime ke list
            anime_list.append({
                'rank': rank,
                'title': title,
                'score': score,
                'info': info
            })
        except Exception as e:
            # Jika ada error saat parsing satu item, skip dan lanjut ke item berikutnya
            continue
    
    return anime_list

def parse_seasonal_anime(html):
    """
    Fungsi untuk mengurai/parsing data Anime Musiman dari MyAnimeList
    
    Parameter:
    - html: konten HTML dari halaman Seasonal Anime
    
    Return: List berisi dictionary data anime (title, score, type, episodes, duration, air_date, synopsis, genres)
    """
    # Parse HTML halaman seasonal anime
    soup = BeautifulSoup(html, 'html.parser')
    
    anime_list = []  # List untuk menampung semua data anime
    
    # Cari semua item anime dengan class 'js-seasonal-anime'
    seasonal_items = soup.find_all('div', class_='js-seasonal-anime')
    
    # Loop setiap item anime
    for idx, item in enumerate(seasonal_items):
        try:
            # Ekstrak judul anime
            title_link = item.find('a', class_='link-title')
            if not title_link:
                continue
            title = title_link.get_text(strip=True)
            
            # Ekstrak score dari hidden span
            score = 'Belum ada rating'
            score_span = item.find('span', class_='js-score')
            if score_span:
                score_text = score_span.get_text(strip=True)
                if score_text and score_text != '0':
                    score = score_text
            
            # Ekstrak info tanggal tayang, episodes, dan duration
            air_date = 'Tidak diketahui'
            episodes = 'Tidak diketahui'
            duration = 'Tidak diketahui'
            
            info_div = item.find('div', class_='info')
            if info_div:
                info_spans = info_div.find_all('span', class_='item')
                
                # Span pertama: tanggal
                if len(info_spans) > 0:
                    air_date = info_spans[0].get_text(strip=True)
                
                # Span kedua: episodes dan duration
                if len(info_spans) > 1:
                    span_text = info_spans[1].get_text(strip=True)
                    # Format: "? eps , 0 min" atau "12 eps , 24 min"
                    parts = span_text.split(',')
                    if len(parts) >= 1:
                        episodes = parts[0].strip()
                    if len(parts) >= 2:
                        duration = parts[1].strip()
            
            # Ekstrak tipe anime dari header di atas (TV, Movie, OVA, dll)
            # Ini biasanya ada di parent container
            anime_type = 'TV'  # Default
            parent_list = item.find_parent('div', class_='seasonal-anime-list')
            if parent_list:
                header = parent_list.find('div', class_='anime-header')
                if header:
                    anime_type = header.get_text(strip=True)
            
            # Ekstrak genre
            genres = []
            genres_div = item.find('div', class_='genres-inner')
            if genres_div:
                genre_links = genres_div.find_all('a')
                genres = [link.get_text(strip=True) for link in genre_links]
            genres_str = ', '.join(genres) if genres else 'Tidak ada info genre'
            
            # Ekstrak sinopsis
            synopsis = 'Tidak ada sinopsis'
            synopsis_div = item.find('div', class_='synopsis')
            if synopsis_div:
                # Bersihkan teks synopsis
                synopsis_text = synopsis_div.get_text(strip=True)
                # Hilangkan bagian Studio, Source, dll
                synopsis_text = re.sub(r'(Studio|Source|Theme|Demographic).*', '', synopsis_text)
                synopsis_text = synopsis_text.strip()
                
                if synopsis_text:
                    if len(synopsis_text) > 200:
                        synopsis = synopsis_text[:197] + '...'
                    else:
                        synopsis = synopsis_text
            
            # Tambahkan data anime ke list
            anime_list.append({
                'title': title,
                'score': score,
                'type': anime_type,
                'episodes': episodes,
                'duration': duration,
                'air_date': air_date,
                'genres': genres_str,
                'synopsis': synopsis
            })
        
        except Exception as e:
            # Jika ada error saat parsing satu item, skip dan lanjut ke item berikutnya
            continue
    
    return anime_list

# ========== MAIN PROGRAM ==========
if __name__ == "__main__":
    """
    Bagian Main Program - Dijalankan ketika file ini dieksekusi langsung
    """
    print("=" * 60)
    print("MyAnimeList Scraper with Redis Cache")
    print("=" * 60)
    
    # ========== OPSI 1: Scrape Top Anime ==========
    print("\n[1] Scraping Top Anime...")
    # URL halaman Top Anime di MyAnimeList
    top_anime_url = "https://myanimelist.net/topanime.php"
    # Kunci Redis untuk menyimpan cache Top Anime
    redis_key_top = "mal_top_anime"
    
    # Ambil HTML dari website (atau dari cache jika sudah ada)
    html_top = fetch_and_store(top_anime_url, redis_key_top)
    # Parse/ekstrak data anime dari HTML
    top_anime = parse_top_anime(html_top)
    
    # Tampilkan hasil scraping Top Anime
    print(f"\nTop {len(top_anime)} Anime:")
    for anime in top_anime[:10]:  # Tampilkan 10 anime teratas saja
        print(f"\nRank {anime['rank']}: {anime['title']}")
        print(f"  Score: {anime['score']}")
        print(f"  Info: {anime['info']}")
    
    # ========== OPSI 2: Scrape Seasonal Anime ==========
    print("\n" + "=" * 60)
    print("\n[2] Scraping Seasonal Anime...")
    # URL halaman Seasonal Anime di MyAnimeList
    seasonal_url = "https://myanimelist.net/anime/season"
    # Kunci Redis untuk menyimpan cache Seasonal Anime
    redis_key_seasonal = "mal_seasonal_anime"
    
    # Ambil HTML dari website (atau dari cache jika sudah ada)
    html_seasonal = fetch_and_store(seasonal_url, redis_key_seasonal)
    # Parse/ekstrak data anime dari HTML
    seasonal_anime = parse_seasonal_anime(html_seasonal)
    
    # Tampilkan hasil scraping Seasonal Anime dengan format yang lebih rapi
    print(f"\n{'='*90}") 
    print(f"{'DAFTAR ANIME MUSIMAN':^90}")
    print(f"Ditemukan: {len(seasonal_anime)} Anime")
    print(f"{'='*90}\n")
    
    for idx, anime in enumerate(seasonal_anime[:15], 1):  # Tampilkan 15 anime pertama
        print(f"+{'-' * 88}+")
        print(f"| [{idx:2d}] {anime['title'][:80]:<80} |")
        print(f"+{'-' * 88}+")
        print(f"| Score     : {anime['score']:<75} |")
        print(f"| Tipe      : {anime['type']:<75} |")
        print(f"| Episodes  : {anime['episodes']:<75} |")
        print(f"| Durasi    : {anime['duration']:<75} |")
        print(f"| Tayang    : {anime['air_date']:<75} |")
        print(f"| Genre     : {anime['genres'][:75]:<75} |")
        synopsis_line1 = anime['synopsis'][:75]
        print(f"| Sinopsis  : {synopsis_line1:<75} |")
        if len(anime['synopsis']) > 75:
            remaining = anime['synopsis'][75:]
            while remaining:
                chunk = remaining[:77]
                print(f"|             {chunk:<77} |")
                remaining = remaining[77:]
        print(f"+{'-' * 88}+\n")
    
    print("\n" + "=" * 60)
    print("Selesai!")
    print("=" * 60)

# ========== CATATAN PENTING ==========
# 1. Install library yang diperlukan: pip install requests beautifulsoup4 redis
# 2. Pastikan Redis server berjalan di komputer Anda (port default 6379).
#    Download Redis: https://redis.io/download atau gunakan Docker
# 3. Script ini mengambil halaman MyAnimeList, menyimpannya di Redis cache, 
#    lalu mengekstrak data anime.
# 4. Script ini scrape 2 jenis data:
#    - Top Anime (anime dengan rating tertinggi)
#    - Seasonal Anime (anime yang tayang di musim ini)
# 5. Jangan spam request! Hormati server MyAnimeList dengan memberi jeda.
# 6. Untuk penggunaan production, pertimbangkan menggunakan API resmi:
#    https://myanimelist.net/apiconfig
# 7. Web scraping bisa berubah jika struktur HTML website berubah