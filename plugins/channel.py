#--| This code created by: Jisshu_bots & SilentXBotz |--#
import re
import hashlib
import asyncio
from info import *
from utils import *
from pyrogram import Client, filters
from database.users_chats_db import db
from database.ia_filterdb import save_file, unpack_new_file_id
from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
import aiohttp
from typing import Optional
from collections import defaultdict

CAPTION_LANGUAGES = ["Bhojpuri", "Hindi", "Bengali", "Tamil", "English", "Bangla", "Telugu", "Malayalam", "Kannada", "Marathi", "Punjabi", "Bengoli", "Gujrati", "Korean", "Gujarati", "Spanish", "French", "German", "Chinese", "Arabic", "Portuguese", "Russian", "Japanese", "Odia", "Assamese", "Urdu"]

UPDATE_CAPTION = """<b><blockquote>🎬 𝖭𝖤𝖶 𝖥𝖨𝖫𝖤 𝖠𝖣𝖣𝖤𝖣 ✅</blockquote>

📂 <b>Título:</b> {}
{}{}{}
<blockquote>🚀 Archivos de Telegram ✨</blockquote>

{}</b>"""

QUALITY_CAPTION = """📦 {} : {}\n"""

# Botón de descarga que se agregará al final del mensaje

# Almacenamiento para guardar la información de las películas por ID
movie_storage = {}

notified_movies = set()
movie_files = defaultdict(list)
POST_DELAY = 10 
processing_movies = set() 

# Media filter
media_filter = filters.document | filters.video | filters.audio

@Client.on_message(filters.chat(CHANNELS) & media_filter)
async def media(bot, message):
    bot_id = bot.me.id
    media = getattr(message, message.media.value, None)
    if media.mime_type in ['video/mp4', 'video/x-matroska','document/mp4']: 
        media.file_type = message.media.value
        media.caption = message.caption
        success_sts = await save_file(media)
        if success_sts == 'suc' and await db.get_send_movie_update_status(bot_id):
            file_id, file_ref = unpack_new_file_id(media.file_id)
            await queue_movie_file(bot, media)
            

async def queue_movie_file(bot, media):
    try:
        file_name = await movie_name_format(media.file_name)
        caption = await movie_name_format(media.caption)
        year_match = re.search(r"\b(19|20)\d{2}\b", caption)
        year = year_match.group(0) if year_match else None
        season_match = re.search(r"(?i)(?:s|season)0*(\d{1,2})", caption) or re.search(r"(?i)(?:s|season)0*(\d{1,2})", file_name)
        if year:
            file_name = file_name[:file_name.find(year) + 4]
        elif season_match:
            season = season_match.group(1)
            file_name = file_name[:file_name.find(season) + 1]        
        quality = await get_qualities(caption) or "HDRip"
        jisshuquality = await Jisshu_qualities(caption, media.file_name) or "720p"
        language = ", ".join([lang for lang in CAPTION_LANGUAGES if lang.lower() in caption.lower()]) or "Not Idea"
        file_size_str = format_file_size(media.file_size)  
        file_id, file_ref = unpack_new_file_id(media.file_id)
        
        # Agregar archivo a la cola existente
        movie_files[file_name].append({
            "quality": quality,
            "jisshuquality": jisshuquality,
            "file_id": file_id,
            "file_size": file_size_str,
            "caption": caption,
            "language": language,
            "year": year,
            "file_type": media.mime_type.split('/')[0] if media.mime_type else "document"  # Determinar tipo de archivo
        })        
        
        # Guardar también en movie_storage para acceso directo
        # Generar un ID consistente basado en el nombre del archivo
        movie_id = hashlib.md5(file_name.encode()).hexdigest()[:10]
        
        # Inicializar la entrada si no existe
        if movie_id not in movie_storage:
            movie_storage[movie_id] = {
                "title": file_name,
                "year": year,
                "rating": "",
                "plot": "",
                "files": [],
                "poster": "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
            }
        
        # Agregar este archivo a la lista de archivos de la película
        movie_storage[movie_id]["files"].append({
            "quality": quality,
            "jisshuquality": jisshuquality,
            "file_id": file_id,
            "file_size": file_size_str,
            "caption": caption,
            "language": language,
            "year": year,
            "file_type": media.mime_type.split('/')[0] if media.mime_type else "document"  # Determinar tipo de archivo
        })
        
        if file_name in processing_movies:
            return       
        processing_movies.add(file_name)
        try:
            await asyncio.sleep(POST_DELAY)
            if file_name in movie_files:
                await send_movie_update(bot, file_name, movie_files[file_name])
                del movie_files[file_name]
        finally:
            processing_movies.remove(file_name)
    except Exception as e:
        print(f"Error in queue_movie_file: {e}")
        if file_name in processing_movies:
            processing_movies.remove(file_name)
        await bot.send_message(LOG_CHANNEL, f'Failed to send movie update. Error - {e}')

async def send_movie_update(bot, title: str, files_info: list):
    try:
        # Obtener información de IMDb
        imdb_info = await get_imdb(title)
        poster = await fetch_movie_poster(title, imdb_info.get("year"))
        
        # Agrupar archivos por calidad
        quality_groups = defaultdict(list)
        for file_info in files_info:
            quality_groups[file_info["jisshuquality"]].append(file_info)
        
        # Crear enlaces de calidad
        quality_links = []
        for quality, quality_files in quality_groups.items():
            file_links = [f"<a href='https://t.me/{temp.U_NAME}?start=file_0_{file['file_id']}'>{file['file_size']}</a>" for file in quality_files]
            quality_links.append(QUALITY_CAPTION.format(quality, " | ".join(file_links)))
        
        quality_text = "\n".join(quality_links)        
        
        # Obtener información de IMDb para el título, año y calificación
        imdb_title = imdb_info.get("title", title)
        imdb_year = imdb_info.get("year", "")
        imdb_rating = imdb_info.get("rating", "")
        imdb_plot = imdb_info.get("plot", "")
        
        # Traducir la descripción si está en inglés
        if imdb_plot and len(imdb_plot) > 10:
            # Verificar si el texto parece estar en inglés (simple verificación)
            # Podríamos integrar una API de traducción aquí si es necesario
            translated_plot = await translate_to_spanish(imdb_plot)
        else:
            translated_plot = ""
        
        # Solo mostrar año, rating y descripción si tienen valores
        year_text = f"📅 <b>Año:</b> {imdb_year}\n" if imdb_year else ""
        rating_text = f"⭐ <b>Calificación:</b> {imdb_rating}\n" if imdb_rating else ""
        # Usar "Descripción" en lugar de "Plot" y verificar que tenga contenido significativo
        plot_text = f"📝 <b>Descripción:</b> {translated_plot}\n" if translated_plot else ""
        
        # Generar un ID único para esta película
        movie_id = hashlib.md5(imdb_title.encode()).hexdigest()[:10]
        
        # Definir image_url antes de usarla
        image_url = poster or "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
        
        # Actualizar la información en movie_storage
        if movie_id in movie_storage:
            # Si ya existe, actualizar con la información de IMDb
            movie_storage[movie_id].update({
                "title": imdb_title,
                "year": imdb_year,
                "rating": imdb_rating,
                "plot": translated_plot,
                "poster": image_url
            })
        else:
            # Si no existe, crear nueva entrada
            movie_storage[movie_id] = {
                "title": imdb_title,
                "year": imdb_year,
                "rating": imdb_rating,
                "plot": translated_plot,
                "files": files_info,  # Guardar la información de los archivos
                "poster": image_url
            }
        
        # Crear el caption con el botón de descarga
        full_caption = UPDATE_CAPTION.format(imdb_title, year_text, rating_text, plot_text, quality_text)
        
        # Crear botón inline
        download_button = InlineKeyboardButton("📥 Descargar", url=f"https://t.me/{temp.U_NAME}?start=movie_{movie_id}")
        reply_markup = InlineKeyboardMarkup([[download_button]])
        
        movie_update_channel = await db.movies_update_channel_id()
        await bot.send_photo(
            chat_id=movie_update_channel if movie_update_channel else MOVIE_UPDATE_CHANNEL,
            photo=image_url,
            caption=full_caption,
            parse_mode=enums.ParseMode.HTML,
            reply_markup=reply_markup
       )
    except Exception as e:
        print('Failed to send movie update. Error - ', e)
        await bot.send_message(LOG_CHANNEL, f'Failed to send movie update. Error - {e}')

async def translate_to_spanish(text):
    """
    Función para traducir texto al español
    Esta es una implementación básica que podría mejorarse con APIs de traducción
    """
    try:
        # Importar el traductor de Google
        from googletrans import Translator
        
        # Crear una instancia del traductor
        translator = Translator()
        
        # Traducir el texto del inglés al español
        translated = translator.translate(text, src='en', dest='es')
        
        # Devolver el texto traducido
        return translated.text
    except Exception as e:
        print(f"Error al traducir el texto: {e}")
        # Si hay un error en la traducción, devolver el texto original
        return text


async def get_imdb(file_name):
    try:
        # Primero intentamos obtener información usando solo el nombre del archivo
        formatted_name = await movie_name_format(file_name)
        imdb = await get_poster(formatted_name)
        
        # Si no obtenemos resultados, intentamos remover la extensión del archivo
        if not imdb:
            # Remover la extensión del archivo
            name_without_extension = re.sub(r'\.\w+$', '', file_name)
            formatted_name = await movie_name_format(name_without_extension)
            imdb = await get_poster(formatted_name)
        
        # Si aún no tenemos resultados, intentamos una búsqueda más general en TMDB
        if not imdb:
            # Buscar en TMDB API
            tmdb_info = await search_tmdb_movie(formatted_name)
            if tmdb_info:
                return tmdb_info
        
        if not imdb:
            return {}
            
        return {
            "title": imdb.get("title", formatted_name),
            "kind": imdb.get("kind", "Movie"),
            "year": imdb.get("year"),
            "rating": imdb.get("rating"),
            "plot": imdb.get("plot"),
            "url": imdb.get("url")
        }
    except Exception as e:
        print(f"IMDB fetch error: {e}")
        return {}


async def search_tmdb_movie(query):
    """Buscar película en TMDB API como respaldo cuando IMDB falla"""
    try:
        import aiohttp
        import json
        
        # Usar la API key de TMDB desde info.py
        tmdb_api_key = TMDB_API_KEY
        
        # Formatear la consulta
        search_query = query.replace(" ", "%20")
        
        # Construir la URL de búsqueda
        url = f"https://api.themoviedb.org/3/search/movie?api_key={tmdb_api_key}&query={search_query}&language=es-ES"
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    if data.get("results"):
                        # Tomar el primer resultado
                        movie = data["results"][0]
                        
                        # Obtener detalles adicionales
                        movie_id = movie["id"]
                        details_url = f"https://api.themoviedb.org/3/movie/{movie_id}?api_key={tmdb_api_key}&language=es-ES"
                        async with session.get(details_url) as details_response:
                            if details_response.status == 200:
                                details = await details_response.json()
                                
                                # Construir el objeto con la información
                                return {
                                    "title": movie.get("title", query),
                                    "year": movie.get("release_date", "")[:4] if movie.get("release_date") else "",
                                    "rating": str(movie.get("vote_average", "")),
                                    "plot": details.get("overview", ""),
                                    "kind": "Movie",
                                    "url": f"https://www.themoviedb.org/movie/{movie_id}"
                                }
        return None
    except Exception as e:
        print(f"TMDB search error: {e}")
        return None

async def fetch_movie_poster(title: str, year: Optional[int] = None) -> Optional[str]:
    async with aiohttp.ClientSession() as session:
        query = title.strip().replace(" ", "+")
        url = f"https://jisshuapis.vercel.app/api.php?query={query}"
        try:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as res:
                if res.status != 200:
                    print(f"API Error: HTTP {res.status}")
                    # Usar una imagen por defecto si no se encuentra el póster
                    return "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
                data = await res.json()
                
                for key in ["jisshu-2", "jisshu-3", "jisshu-4"]:
                    posters = data.get(key)
                    if posters and isinstance(posters, list) and posters:
                        return posters[0]

                print(f"No Poster Found in jisshu-2/3/4 for Title: {title}")
                # Usar una imagen por defecto si no se encuentra el póster
                return "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
        except aiohttp.ClientError as e:
            print(f"Network Error: {e}")
            # Usar una imagen por defecto si hay error de red
            return "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
        except asyncio.TimeoutError:
            print("Request Timed Out")
            # Usar una imagen por defecto si hay timeout
            return "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"
        except Exception as e:
            print(f"Unexpected Error: {e}")
            # Usar una imagen por defecto si hay cualquier otro error
            return "https://te.legra.ph/file/88d845b4f8a024a71465d.jpg"

def generate_unique_id(movie_name):
    return hashlib.md5(movie_name.encode('utf-8')).hexdigest()[:5]
    
async def get_qualities(text):
    qualities = ["480p", "720p", "720p HEVC", "1080p", "ORG", "org", "hdcam", "HDCAM", "HQ", "hq", "HDRip", "hdrip",
                 "camrip", "WEB-DL", "CAMRip", "hdtc", "predvd", "DVDscr", "dvdscr", "dvdrip", "HDTC", "dvdscreen", "HDTS", "hdts"]
    found_qualities = [q for q in qualities if q.lower() in text.lower()]
    return ", ".join(found_qualities) or "HDRip"

async def Jisshu_qualities(text, file_name):
    qualities = ["480p", "720p", "720p HEVC", "1080p", "1080p HEVC", "2160p"]
    combined_text = (text.lower() + " " + file_name.lower()).strip()
    if "hevc" in combined_text:
        for quality in qualities:
            if "HEVC" in quality and quality.split()[0].lower() in combined_text:
                return quality
    for quality in qualities:
        if "HEVC" not in quality and quality.lower() in combined_text:
            return quality
    return "720p"

async def movie_name_format(file_name):
    # Remover extensiones de archivo comunes
    file_name = re.sub(r'\.\w+$', '', file_name)
    
    # Remover patrones de fecha comunes (YYYY, MM-DD-YYYY, DD-MM-YYYY, etc.)
    file_name = re.sub(r'\b\d{4}[-._]\d{1,2}[-._]\d{1,2}\b', '', file_name)  # YYYY-MM-DD, YYYY.MM.DD, YYYY_MM_DD
    file_name = re.sub(r'\b\d{1,2}[-._]\d{1,2}[-._]\d{4}\b', '', file_name)  # MM-DD-YYYY, DD-MM-YYYY, etc.
    file_name = re.sub(r'\b\d{4}\b', '', file_name)  # Años individuales
    
    # Remover hashes, códigos y caracteres especiales
    file_name = re.sub(r'[a-fA-F0-9]{8,}', '', file_name)  # Hashes largos
    file_name = re.sub(r'\b[a-fA-F0-9]{32}\b', '', file_name)  # MD5
    file_name = re.sub(r'\b[A-Z0-9]{10,}\b', '', file_name)  # Códigos largos
    
    # Remover términos de idioma comunes que pueden interferir con la búsqueda
    language_terms = [
        r'\b(Lat|Latino|Spanish|Español|Castellano|Dual|Subtitulado|Sub|Ingles|English|Eng)\b',
        r'\b(Dual[-._]Lat|Lat[-._]Dual)\b',
        r'\b(Sub[-._]Lat|Lat[-._]Sub)\b'
    ]
    
    for term in language_terms:
        file_name = re.sub(term, '', file_name, flags=re.IGNORECASE)
    
    # Remover palabras clave comunes no deseadas
    unwanted_patterns = [
        r'\b(1080p|720p|480p|2160p|HDRip|BRRip|WEBRip|DVDRip|BluRay|HDTV|x264|x265|h264|h265|AAC|MP3|FLAC)\b',
        r'\b(HD|SD|FULL|DUAL|LATINO|SPANISH|ENGLISH|SUBBED|UNTOUCHED|EXTENDED|THEATRICAL)\b',
        r'\b(VF|VFF|VO|VOSTFR|Mux|DL|Rip|Remux)\b',
        r'\[[^\]]*\]',  # Corchetes y su contenido
        r'\([^)]*\)',   # Paréntesis y su contenido
        r'http\S+',     # URLs
        r'@\w+',        # Menciones
        r'#\w+',        # Hashtags
        r'_',           # Guiones bajos
        r'\.',          # Puntos
        r'-',           # Guiones
        r':',           # Dos puntos
        r';',           # Punto y coma
        r"'",           # Apóstrofes
        r'"',           # Comillas
        r'!',           # Signos de exclamación
        r'\+',          # Signos más
        r'~',           # Tildes
        r'\*',          # Asteriscos
        r'\$',          # Símbolo de dólar
        r'%',           # Porcentaje
        r'\^',          # Circunflejo
        r'&',           # Ampersand
        r'=',           # Signo igual
    ]
    
    for pattern in unwanted_patterns:
        file_name = re.sub(pattern, ' ', file_name, flags=re.IGNORECASE)
    
    # Limpiar espacios múltiples y espacios al inicio/fin
    file_name = re.sub(r'\s+', ' ', file_name).strip()
    
    # Capitalizar la primera letra de cada palabra si el nombre no está vacío
    if file_name:
        file_name = file_name.title()
    
    return file_name

def format_file_size(size_bytes):
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if size_bytes < 1024:
            return f"{size_bytes:.2f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.2f} PB"

@Client.on_message(filters.private & filters.command("start"))
async def start_command(bot, message):
    user_id = message.from_user.id
    text = message.text.split()
    
    if len(text) > 1:
        # Verificar si es un comando de descarga de película
        if text[1].startswith("movie_"):
            movie_id = text[1][6:]  # Eliminar "movie_" del inicio
            
            # Buscar la película en el almacenamiento
            if movie_id in movie_storage:
                movie_info = movie_storage[movie_id]
                
                # Crear mensaje con la ficha técnica
                title = movie_info["title"]
                year = movie_info["year"]
                rating = movie_info["rating"]
                plot = movie_info["plot"]
                poster = movie_info["poster"]
                
                # Crear el mensaje con la ficha técnica
                ficha_text = f"🎬 <b>{title}</b>\n"
                if year:
                    ficha_text += f"📅 <b>Año:</b> {year}\n"
                if rating:
                    ficha_text += f"⭐ <b>Calificación:</b> {rating}\n"
                if plot:
                    ficha_text += f"📝 <b>Descripción:</b> {plot}\n"
                
                ficha_text += "\n📥 <b>Archivos disponibles:</b>\n"
                
                # Enviar el mensaje con el póster y la ficha técnica
                if poster:
                    await message.reply_photo(
                        photo=poster,
                        caption=ficha_text,
                        parse_mode=enums.ParseMode.HTML
                    )
                else:
                    await message.reply_text(
                        text=ficha_text,
                        parse_mode=enums.ParseMode.HTML
                    )
                
                # Enviar los archivos reales después de la ficha
                for file_info in movie_info["files"]:
                    try:
                        # Usar el tipo de archivo almacenado
                        file_type = file_info.get('file_type', 'document')
                        file_id = file_info['file_id']
                        
                        # Enviar el archivo usando el método correcto según su tipo
                        if file_type == 'video':
                            # Es un video
                            await bot.send_video(
                                chat_id=message.chat.id,
                                video=file_id,
                                caption=f"📦 {file_info['jisshuquality']} - {file_info['file_size']}",
                                parse_mode=enums.ParseMode.HTML
                            )
                        elif file_type == 'audio':
                            # Es un audio
                            await bot.send_audio(
                                chat_id=message.chat.id,
                                audio=file_id,
                                caption=f"📦 {file_info['jisshuquality']} - {file_info['file_size']}",
                                parse_mode=enums.ParseMode.HTML
                            )
                        else:
                            # Es un documento
                            await bot.send_document(
                                chat_id=message.chat.id,
                                document=file_id,
                                caption=f"📦 {file_info['jisshuquality']} - {file_info['file_size']}",
                                parse_mode=enums.ParseMode.HTML
                            )
                    except Exception as e:
                        print(f"Error al enviar archivo: {e}")
                        # Si no se puede enviar el archivo, enviar un mensaje simple
                        await message.reply_text(
                            text=f"📦 {file_info['jisshuquality']} - {file_info['file_size']}",
                            parse_mode=enums.ParseMode.HTML
                        )
            else:
                # Debug: Mostrar qué ID no se encontró
                print(f"ID de película no encontrado: {movie_id}")
                print(f"IDs disponibles: {list(movie_storage.keys())}")
                await message.reply_text(" Lo siento, no pude encontrar la información de esa película.")
            return
    
    # Comando start normal
    await message.reply_text(" ¡Bienvenido al bot! Envía /help para ver los comandos disponibles.")
