import os
import zipfile
import json
import base64
import hashlib
import html
import re
import uuid
import urllib.parse
from io import BytesIO

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    send_file
)

from flask_sqlalchemy import SQLAlchemy

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from pypdf import PdfWriter, PdfReader
import pikepdf

from PIL import (
    Image,
    ImageEnhance,
    ImageFilter,
    ImageOps,
    ImageDraw,
    ImageFont
)

from docx import Document

import fitz

import pytesseract


app = Flask(__name__)

import os
from dotenv import load_dotenv

load_dotenv()
# ==========================================
# APP CONFIGURATION
# ==========================================

app.config["SECRET_KEY"] = os.getenv("SECRET_KEY")


# ==========================================
# DATABASE CONFIGURATION
# ==========================================

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///cloudnest.db"

app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


# ==========================================
# USER MODEL
# ==========================================

class User(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    email = db.Column(
        db.String(120),
        unique=True,
        nullable=False
    )

    password = db.Column(
        db.String(200),
        nullable=False
    )


# ==========================================
# HELPER FUNCTIONS
# ==========================================

def login_required():

    return "user_id" in session


def get_output_folder():

    output_folder = os.path.join(
        app.root_path,
        "static",
        "outputs"
    )

    os.makedirs(
        output_folder,
        exist_ok=True
    )

    return output_folder


def allowed_image(filename):

    if not filename:
        return False

    return filename.lower().endswith(
        (
            ".jpg",
            ".jpeg",
            ".png",
            ".webp",
            ".bmp"
        )
    )


def send_output_file(
    filename,
    download_name
):

    file_path = os.path.join(
        get_output_folder(),
        filename
    )

    if not os.path.exists(file_path):

        flash(
            "Output file not found."
        )

        return redirect(
            url_for("image_tools")
        )

    return send_file(
        file_path,
        as_attachment=True,
        download_name=download_name
    )


# ==========================================
# HOME
# ==========================================

@app.route("/")
def home():

    return render_template(
        "index.html"
    )


# ==========================================
# REGISTER
# ==========================================

@app.route(
    "/register",
    methods=["GET", "POST"]
)
def register():

    if request.method == "POST":

        name = request.form.get(
            "name",
            ""
        ).strip()

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        if not name or not email or not password:

            flash(
                "Please fill in all fields."
            )

            return redirect(
                url_for("register")
            )

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:

            flash(
                "Email already registered."
            )

            return redirect(
                url_for("register")
            )

        hashed_password = generate_password_hash(
            password
        )

        new_user = User(
            name=name,
            email=email,
            password=hashed_password
        )

        db.session.add(
            new_user
        )

        db.session.commit()

        flash(
            "Registration successful! You can now login."
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "register.html"
    )


# ==========================================
# LOGIN
# ==========================================

@app.route(
    "/login",
    methods=["GET", "POST"]
)
def login():

    if request.method == "POST":

        email = request.form.get(
            "email",
            ""
        ).strip().lower()

        password = request.form.get(
            "password",
            ""
        )

        user = User.query.filter_by(
            email=email
        ).first()

        if user and check_password_hash(
            user.password,
            password
        ):

            session["user_id"] = user.id

            session["user_name"] = user.name

            return redirect(
                url_for("dashboard")
            )

        flash(
            "Invalid email or password."
        )

        return redirect(
            url_for("login")
        )

    return render_template(
        "login.html"
    )


# ==========================================
# DASHBOARD
# ==========================================

@app.route("/dashboard")
def dashboard():

    if not login_required():

        return redirect(
            url_for("login")
        )

    return render_template(
        "dashboard.html",
        name=session["user_name"]
    )



# ==========================================
# PDF TOOLS PAGE
# ==========================================

@app.route("/pdf-tools")
def pdf_tools():

    if not login_required():
        return redirect(url_for("login"))

    return render_template(
        "pdf_tools.html",
        name=session["user_name"]
    )


# ==========================================
# MERGE PDF
# ==========================================

@app.route("/merge-pdf", methods=["GET", "POST"])
def merge_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        files = request.files.getlist("pdf_files")

        if len(files) < 2:
            flash("Please select at least two PDF files.")
            return redirect(url_for("merge_pdf"))

        writer = PdfWriter()

        for file in files:

            if file and file.filename and file.filename.lower().endswith(".pdf"):

                reader = PdfReader(BytesIO(file.read()))

                for page in reader.pages:
                    writer.add_page(page)

        output_folder = get_output_folder()
        output_path = os.path.join(output_folder, "merged_document.pdf")

        with open(output_path, "wb") as output_file:
            writer.write(output_file)

        add_history("PDF - Merge PDF", "merge_pdf")

        return redirect(url_for("download_merged_pdf"))

    return render_template(
        "merge_pdf.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD MERGED PDF
# ==========================================

@app.route("/download-merged-pdf")
def download_merged_pdf():

                        if not login_required():
                            return redirect(url_for("login"))

                        return send_output_file(
                            "merged_document.pdf",
                            "CloudNest_Merged.pdf"
                        )


# ==========================================
# SPLIT PDF
# =======================================
@app.route("/split-pdf", methods=["GET", "POST"])
def split_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("pdf_file")
        start_page = request.form.get("start_page", type=int)
        end_page = request.form.get("end_page", type=int)                    

    if not file or not file.filename:
        flash("Please select a PDF file.")
        return redirect(url_for("split_pdf"))

    if not file.filename.lower().endswith(".pdf"):
        flash("Please upload a valid PDF file.")
        return redirect(url_for("split_pdf"))

        if (
            not start_page
            or not end_page
            or start_page < 1
            or end_page < start_page
        ):
            flash("Please enter a valid page range.")
            return redirect(url_for("split_pdf"))

        reader = PdfReader(BytesIO(file.read()))
        total_pages = len(reader.pages)

        if start_page > total_pages:
            flash(f"Start page cannot be greater than {total_pages}.")
            return redirect(url_for("split_pdf"))

        if end_page > total_pages:
            flash(f"End page cannot be greater than {total_pages}.")
            return redirect(url_for("split_pdf"))

        writer = PdfWriter()

        for page_number in range(start_page - 1, end_page):
            writer.add_page(reader.pages[page_number])

        output_folder = get_output_folder()
        output_path = os.path.join(output_folder, "split_document.pdf")

        with open(output_path, "wb") as output_file:
            writer.write(output_file)

        add_history("PDF - Split PDF", "split_pdf")

        return redirect(url_for("download_split_pdf"))

    return render_template(
        "split_pdf.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD SPLIT PDF
# ==========================================

@app.route("/download-split-pdf")
def download_split_pdf():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "split_document.pdf",
        "CloudNest_Split.pdf"
    )


# ==========================================
# COMPRESS PDF
# ==========================================

@app.route("/compress-pdf", methods=["GET", "POST"])
def compress_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("pdf_file")

        compression_level = request.form.get(
            "compression_level",
            "standard"
        )

        if not file or not file.filename:
            flash("Please select a PDF file.")
            return redirect(url_for("compress_pdf"))

        if not file.filename.lower().endswith(".pdf"):
            flash("Please upload a valid PDF file.")
            return redirect(url_for("compress_pdf"))

        try:

            original_data = file.read()
            original_size = len(original_data)

            input_stream = BytesIO(original_data)
            output_stream = BytesIO()

            pdf = pikepdf.Pdf.open(input_stream)

            if compression_level == "maximum":

                pdf.save(
                    output_stream,
                    compress_streams=True,
                    recompress_flate=True,
                    object_stream_mode=pikepdf.ObjectStreamMode.generate
                )

            else:

                pdf.save(
                    output_stream,
                    compress_streams=True,
                    object_stream_mode=pikepdf.ObjectStreamMode.generate
                )

            pdf.close()

            compressed_data = output_stream.getvalue()
            compressed_size = len(compressed_data)

            if compressed_size >= original_size:
                compressed_data = original_data
                compressed_size = original_size

            output_folder = get_output_folder()
            output_path = os.path.join(
                output_folder,
                "compressed_document.pdf"
            )

            with open(output_path, "wb") as output_file:
                output_file.write(compressed_data)

            add_history("PDF - Compress PDF", "compress_pdf")

            return redirect(url_for("download_compressed_pdf"))

        except Exception as error:

            print("Compression error:", error)

            flash("Unable to compress this PDF. Please try another PDF.")
            return redirect(url_for("compress_pdf"))

    return render_template(
        "compress_pdf.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD COMPRESSED PDF
# ==========================================

@app.route("/download-compressed-pdf")
def download_compressed_pdf():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "compressed_document.pdf",
        "CloudNest_Compressed.pdf"
    )


# ==========================================
# PDF TO IMAGE
# ==========================================

@app.route("/pdf-to-image", methods=["GET", "POST"])
def pdf_to_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("pdf_file")

        if not file or not file.filename:
            flash("Please select a PDF file.")
            return redirect(url_for("pdf_to_image"))

        if not file.filename.lower().endswith(".pdf"):
            flash("Please upload a valid PDF file.")
            return redirect(url_for("pdf_to_image"))

        try:

            pdf_data = file.read()

            pdf = fitz.open(
                stream=pdf_data,
                filetype="pdf"
            )

            output_folder = os.path.join(
                get_output_folder(),
                "pdf_images"
            )

            os.makedirs(output_folder, exist_ok=True)

            zip_path = os.path.join(
                get_output_folder(),
                "CloudNest_PDF_Images.zip"
            )

            if os.path.exists(zip_path):
                os.remove(zip_path)

            image_files = []

            for page_number in range(len(pdf)):

                page = pdf.load_page(page_number)
                matrix = fitz.Matrix(2, 2)

                pix = page.get_pixmap(
                    matrix=matrix,
                    alpha=False
                )

                image_filename = f"page_{page_number + 1}.png"

                image_path = os.path.join(
                    output_folder,
                    image_filename
                )

                pix.save(image_path)
                image_files.append(image_path)

            pdf.close()

            with zipfile.ZipFile(
                zip_path,
                "w",
                zipfile.ZIP_DEFLATED
            ) as zip_file:

                for image_path in image_files:
                    zip_file.write(
                        image_path,
                        os.path.basename(image_path)
                    )

            for image_path in image_files:

                if os.path.exists(image_path):
                    os.remove(image_path)

            add_history("PDF - PDF to Image", "pdf_to_image")

            return redirect(url_for("download_pdf_images"))

        except Exception as error:

            print("PDF to Image error:", error)

            flash("Unable to convert this PDF. Please try another PDF.")
            return redirect(url_for("pdf_to_image"))

    return render_template(
        "pdf_to_image.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD PDF IMAGES
# ==========================================

@app.route("/download-pdf-images")
def download_pdf_images():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "CloudNest_PDF_Images.zip",
        "CloudNest_PDF_Images.zip"
    )


# ==========================================
# IMAGE TO PDF
# ==========================================

@app.route("/image-to-pdf", methods=["GET", "POST"])
def image_to_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        files = request.files.getlist("image_files")
        valid_files = []

        for file in files:

            if file and file.filename:

                if allowed_image(file.filename):
                    valid_files.append(file)

        if not valid_files:
            flash("Please select at least one image.")
            return redirect(url_for("image_to_pdf"))

        try:

            images = []

            for file in valid_files:

                image = Image.open(file)

                if image.mode != "RGB":
                    image = image.convert("RGB")

                images.append(image.copy())

            output_path = os.path.join(
                get_output_folder(),
                "image_to_pdf.pdf"
            )

            first_image = images[0]
            remaining_images = images[1:]

            first_image.save(
                output_path,
                "PDF",
                resolution=100.0,
                save_all=True,
                append_images=remaining_images
            )

            for image in images:
                image.close()

            add_history("PDF - Image to PDF", "image_to_pdf")

            return redirect(url_for("download_image_pdf"))

        except Exception as error:

            print("Image to PDF error:", error)

            flash("Unable to convert images to PDF.")
            return redirect(url_for("image_to_pdf"))

    return render_template(
        "image_to_pdf.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD IMAGE PDF
# ==========================================

@app.route("/download-image-pdf")
def download_image_pdf():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "image_to_pdf.pdf",
        "CloudNest_Image_to_PDF.pdf"
    )


# ==========================================
# PDF TO WORD
# ==========================================

@app.route("/pdf-to-word", methods=["GET", "POST"])
def pdf_to_word():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("pdf_file")

        if not file or not file.filename:
            flash("Please select a PDF file.")
            return redirect(url_for("pdf_to_word"))

        if not file.filename.lower().endswith(".pdf"):
            flash("Please upload a valid PDF file.")
            return redirect(url_for("pdf_to_word"))

        try:

            pdf_data = file.read()

            reader = PdfReader(BytesIO(pdf_data))
            document = Document()

            for page_number, page in enumerate(reader.pages):

                text = page.extract_text()

                if text:

                    paragraphs = text.split("\n")

                    for paragraph in paragraphs:

                        paragraph = paragraph.strip()

                        if paragraph:
                            document.add_paragraph(paragraph)

                if page_number < len(reader.pages) - 1:
                    document.add_page_break()

            output_path = os.path.join(
                get_output_folder(),
                "pdf_to_word.docx"
            )

            document.save(output_path)

            add_history("PDF - PDF to Word", "pdf_to_word")

            return redirect(url_for("download_pdf_to_word"))

        except Exception as error:

            print("PDF to Word error:", error)

            flash("Unable to convert this PDF to Word.")
            return redirect(url_for("pdf_to_word"))

    return render_template(
        "pdf_to_word.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD PDF TO WORD
# ==========================================

@app.route("/download-pdf-to-word")
def download_pdf_to_word():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "pdf_to_word.docx",
        "CloudNest_PDF_to_Word.docx"
    )


# ==========================================
# WORD TO PDF
# ==========================================

@app.route("/word-to-pdf", methods=["GET", "POST"])
def word_to_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("word_file")

        if not file or not file.filename:
            flash("Please select a Word file.")
            return redirect(url_for("word_to_pdf"))

        if not file.filename.lower().endswith((".doc", ".docx")):
            flash("Please upload a valid Word file.")
            return redirect(url_for("word_to_pdf"))

        try:

            input_folder = os.path.join(
                get_output_folder(),
                "word_input"
            )

            os.makedirs(input_folder, exist_ok=True)

            input_path = os.path.join(
                input_folder,
                file.filename
            )

            file.save(input_path)

            output_folder = get_output_folder()

            libreoffice_path = (
                r"C:\Program Files\LibreOffice\program\soffice.exe"
            )

            if not os.path.exists(libreoffice_path):
                flash("LibreOffice was not found.")
                return redirect(url_for("word_to_pdf"))

            import subprocess

            subprocess.run(
                [
                    libreoffice_path,
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    output_folder,
                    input_path
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )

            generated_pdf = os.path.splitext(file.filename)[0] + ".pdf"

            generated_path = os.path.join(
                output_folder,
                generated_pdf
            )

            final_path = os.path.join(
                output_folder,
                "word_to_pdf.pdf"
            )

            if os.path.exists(final_path):
                os.remove(final_path)

            if os.path.exists(generated_path):
                os.rename(generated_path, final_path)

            else:
                flash("Word to PDF conversion failed.")
                return redirect(url_for("word_to_pdf"))

            add_history("PDF - Word to PDF", "word_to_pdf")

            return redirect(url_for("download_word_to_pdf"))

        except Exception as error:

            print("Word to PDF error:", error)

            flash("Unable to convert Word to PDF.")
            return redirect(url_for("word_to_pdf"))

    return render_template(
        "word_to_pdf.html",
        name=session["user_name"]
    )


# ==========================================
# DOWNLOAD WORD TO PDF
# ==========================================

@app.route("/download-word-to-pdf")
def download_word_to_pdf():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "word_to_pdf.pdf",
        "CloudNest_Word_to_PDF.pdf"
    )



# ============================================================
# IMAGE TOOLS PAGE
# ============================================================

@app.route("/image-tools")
def image_tools():

    if not login_required():
        return redirect(url_for("login"))

    return render_template(
        "image_tools.html",
        name=session["user_name"]
    )


# ============================================================
# 1. RESIZE IMAGE
# ============================================================

@app.route("/resize-image", methods=["GET", "POST"])
def resize_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")
        width = request.form.get("width", type=int)
        height = request.form.get("height", type=int)

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("resize_image"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("resize_image"))

        if not width or not height or width <= 0 or height <= 0:
            flash("Please enter valid width and height.")
            return redirect(url_for("resize_image"))

        try:
            image = Image.open(file)

            if image.mode in ("RGBA", "LA"):
                background = Image.new("RGB", image.size, "white")

                if image.mode == "RGBA":
                    background.paste(
                        image,
                        mask=image.getchannel("A")
                    )
                else:
                    background.paste(image)

                image = background
            else:
                image = image.convert("RGB")

            resized_image = image.resize(
                (width, height),
                Image.Resampling.LANCZOS
            )

            output_path = os.path.join(
                get_output_folder(),
                "resized_image.jpg"
            )

            resized_image.save(
                output_path,
                "JPEG",
                quality=95,
                optimize=True
            )

            image.close()
            resized_image.close()

            add_history("Image - Resize Image", "resize_image")

            return redirect(url_for("download_resized_image"))

        except Exception as error:
            print("Resize Image error:", error)
            flash("Unable to resize the image.")
            return redirect(url_for("resize_image"))

    return render_template(
        "resize_image.html",
        name=session["user_name"]
    )


@app.route("/download-resized-image")
def download_resized_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "resized_image.jpg",
        "CloudNest_Resized_Image.jpg"
    )


# ============================================================
# 2. COMPRESS IMAGE
# ============================================================

@app.route("/compress-image", methods=["GET", "POST"])
def compress_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")
        quality = request.form.get("quality", 75, type=int)

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("compress_image"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("compress_image"))

        quality = max(10, min(quality, 95))

        try:
            image = Image.open(file)
            image = image.convert("RGB")

            output_path = os.path.join(
                get_output_folder(),
                "compressed_image.jpg"
            )

            image.save(
                output_path,
                "JPEG",
                quality=quality,
                optimize=True,
                progressive=True
            )

            image.close()

            add_history("Image - Compress Image", "compress_image")

            return redirect(url_for("download_compressed_image"))

        except Exception as error:
            print("Compress Image error:", error)
            flash("Unable to compress the image.")
            return redirect(url_for("compress_image"))

    return render_template(
        "compress_image.html",
        name=session["user_name"]
    )


@app.route("/download-compressed-image")
def download_compressed_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "compressed_image.jpg",
        "CloudNest_Compressed_Image.jpg"
    )


# ============================================================
# 3. CONVERT IMAGE
# ============================================================

@app.route("/convert-image", methods=["GET", "POST"])
def convert_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")

        output_format = request.form.get(
            "output_format",
            "PNG"
        ).upper()

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("convert_image"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("convert_image"))

        if output_format not in ("JPG", "JPEG", "PNG", "WEBP"):
            flash("Invalid output format.")
            return redirect(url_for("convert_image"))

        try:
            image = Image.open(file)

            if output_format in ("JPG", "JPEG"):
                image = image.convert("RGB")
                extension = "jpg"
                save_format = "JPEG"

            elif output_format == "WEBP":
                if image.mode not in ("RGB", "RGBA"):
                    image = image.convert("RGB")

                extension = "webp"
                save_format = "WEBP"

            else:
                extension = "png"
                save_format = "PNG"

            output_filename = f"converted_image.{extension}"

            output_path = os.path.join(
                get_output_folder(),
                output_filename
            )

            image.save(output_path, save_format)
            image.close()

            session["converted_image_filename"] = output_filename

            add_history("Image - Convert Image", "convert_image")

            return redirect(url_for("download_converted_image"))

        except Exception as error:
            print("Convert Image error:", error)
            flash("Unable to convert the image.")
            return redirect(url_for("convert_image"))

    return render_template(
        "convert_image.html",
        name=session["user_name"]
    )


@app.route("/download-converted-image")
def download_converted_image():

    if not login_required():
        return redirect(url_for("login"))

    filename = session.get("converted_image_filename")

    if not filename:
        flash("Converted image not found.")
        return redirect(url_for("convert_image"))

    return send_output_file(
        filename,
        f"CloudNest_{filename}"
    )


# ============================================================
# 4. CROP IMAGE
# ============================================================

@app.route("/crop-image", methods=["GET", "POST"])
def crop_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")
        left = request.form.get("left", type=int)
        top = request.form.get("top", type=int)
        right = request.form.get("right", type=int)
        bottom = request.form.get("bottom", type=int)

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("crop_image"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("crop_image"))

        if left is None or top is None or right is None or bottom is None:
            flash("Please enter all crop values.")
            return redirect(url_for("crop_image"))

        try:
            image = Image.open(file)
            image_width, image_height = image.size

            if (
                left < 0 or top < 0
                or right <= left or bottom <= top
                or right > image_width or bottom > image_height
            ):
                flash(
                    f"Invalid crop area. Image size is {image_width} × {image_height}."
                )
                image.close()
                return redirect(url_for("crop_image"))

            cropped_image = image.crop(
                (left, top, right, bottom)
            )

            output_path = os.path.join(
                get_output_folder(),
                "cropped_image.png"
            )

            cropped_image.save(output_path, "PNG")

            image.close()
            cropped_image.close()

            add_history("Image - Crop Image", "crop_image")

            return redirect(url_for("download_cropped_image"))

        except Exception as error:
            print("Crop Image error:", error)
            flash("Unable to crop the image.")
            return redirect(url_for("crop_image"))

    return render_template(
        "crop_image.html",
        name=session["user_name"]
    )


@app.route("/download-cropped-image")
def download_cropped_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "cropped_image.png",
        "CloudNest_Cropped_Image.png"
    )


# ============================================================
# 5. ROTATE IMAGE
# ============================================================

@app.route("/rotate-image", methods=["GET", "POST"])
def rotate_image():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")
        angle = request.form.get("angle", 90, type=int)

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("rotate_image"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("rotate_image"))

        if angle not in (90, 180, 270):
            flash("Please select 90°, 180° or 270°.")
            return redirect(url_for("rotate_image"))

        try:
            image = Image.open(file)

            rotated_image = image.rotate(
                angle,
                expand=True
            )

            output_path = os.path.join(
                get_output_folder(),
                "rotated_image.png"
            )

            rotated_image.save(output_path, "PNG")

            image.close()
            rotated_image.close()

            add_history("Image - Rotate Image", "rotate_image")

            return redirect(url_for("download_rotated_image"))

        except Exception as error:
            print("Rotate Image error:", error)
            flash("Unable to rotate the image.")
            return redirect(url_for("rotate_image"))

    return render_template(
        "rotate_image.html",
        name=session["user_name"]
    )


@app.route("/download-rotated-image")
def download_rotated_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "rotated_image.png",
        "CloudNest_Rotated_Image.png"
    )


# ============================================================
# 6. IMAGE TO TEXT
# ============================================================

@app.route("/image-to-text", methods=["GET", "POST"])
def image_to_text():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("image_to_text"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("image_to_text"))

        try:
            image = Image.open(file)

            extracted_text = pytesseract.image_to_string(image)

            image.close()

            output_path = os.path.join(
                get_output_folder(),
                "extracted_text.txt"
            )

            with open(output_path, "w", encoding="utf-8") as text_file:
                text_file.write(extracted_text)

            add_history("Image - Image to Text", "image_to_text")

            return redirect(url_for("download_image_text"))

        except Exception as error:
            print("Image to Text error:", error)
            flash("Unable to extract text from this image.")
            return redirect(url_for("image_to_text"))

    return render_template(
        "image_to_text.html",
        name=session["user_name"]
    )


@app.route("/download-image-text")
def download_image_text():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "extracted_text.txt",
        "CloudNest_Extracted_Text.txt"
    )


# ============================================================
# 7. ADD WATERMARK
# ============================================================

@app.route("/add-watermark", methods=["GET", "POST"])
def add_watermark():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")

        watermark_text = request.form.get(
            "watermark_text",
            ""
        ).strip()

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("add_watermark"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("add_watermark"))

        if not watermark_text:
            flash("Please enter watermark text.")
            return redirect(url_for("add_watermark"))

        try:
            image = Image.open(file).convert("RGBA")

            overlay = Image.new(
                "RGBA",
                image.size,
                (255, 255, 255, 0)
            )

            draw = ImageDraw.Draw(overlay)

            try:
                font = ImageFont.truetype("arial.ttf", 36)
            except Exception:
                font = ImageFont.load_default()

            bbox = draw.textbbox(
                (0, 0),
                watermark_text,
                font=font
            )

            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]

            x = image.width - text_width - 30
            y = image.height - text_height - 30

            draw.text(
                (x, y),
                watermark_text,
                font=font,
                fill=(255, 255, 255, 150)
            )

            watermarked_image = Image.alpha_composite(
                image,
                overlay
            )

            output_path = os.path.join(
                get_output_folder(),
                "watermarked_image.png"
            )

            watermarked_image.save(output_path, "PNG")

            image.close()
            overlay.close()
            watermarked_image.close()

            add_history("Image - Add Watermark", "add_watermark")

            return redirect(url_for("download_watermarked_image"))

        except Exception as error:
            print("Watermark error:", error)
            flash("Unable to add watermark.")
            return redirect(url_for("add_watermark"))

    return render_template(
        "add_watermark.html",
        name=session["user_name"]
    )


@app.route("/download-watermarked-image")
def download_watermarked_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "watermarked_image.png",
        "CloudNest_Watermarked_Image.png"
    )


# ============================================================
# 8. IMAGE FILTERS
# ============================================================

@app.route("/image-filters", methods=["GET", "POST"])
def image_filters():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        file = request.files.get("image_file")

        filter_type = request.form.get(
            "filter_type",
            "grayscale"
        )

        if not file or not file.filename:
            flash("Please select an image.")
            return redirect(url_for("image_filters"))

        if not allowed_image(file.filename):
            flash("Please upload a valid image.")
            return redirect(url_for("image_filters"))

        try:
            image = Image.open(file)

            if filter_type == "grayscale":
                filtered_image = ImageOps.grayscale(image)

            elif filter_type == "blur":
                filtered_image = image.filter(
                    ImageFilter.GaussianBlur(radius=3)
                )

            elif filter_type == "sharpen":
                filtered_image = image.filter(ImageFilter.SHARPEN)

            elif filter_type == "edge":
                filtered_image = image.filter(ImageFilter.FIND_EDGES)

            elif filter_type == "brightness":
                enhancer = ImageEnhance.Brightness(image)
                filtered_image = enhancer.enhance(1.3)

            elif filter_type == "contrast":
                enhancer = ImageEnhance.Contrast(image)
                filtered_image = enhancer.enhance(1.4)

            elif filter_type == "invert":
                rgb_image = image.convert("RGB")
                filtered_image = ImageOps.invert(rgb_image)

            elif filter_type == "autocontrast":
                rgb_image = image.convert("RGB")
                filtered_image = ImageOps.autocontrast(rgb_image)

            else:
                filtered_image = image.copy()

            output_path = os.path.join(
                get_output_folder(),
                "filtered_image.png"
            )

            filtered_image.save(output_path, "PNG")

            image.close()
            filtered_image.close()

            add_history("Image - Image Filters", "image_filters")

            return redirect(url_for("download_filtered_image"))

        except Exception as error:
            print("Image Filters error:", error)
            flash("Unable to apply image filter.")
            return redirect(url_for("image_filters"))

    return render_template(
        "image_filters.html",
        name=session["user_name"]
    )


@app.route("/download-filtered-image")
def download_filtered_image():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "filtered_image.png",
        "CloudNest_Filtered_Image.png"
    )


# ============================================================
# TEXT TOOLS PAGE
# ============================================================

@app.route("/text-tools")
def text_tools():

    if not login_required():
        return redirect(url_for("login"))

    return render_template(
        "text_tools.html",
        name=session["user_name"]
    )


# ============================================================
# 1. WORD COUNTER
# ============================================================

@app.route("/word-counter", methods=["GET", "POST"])
def word_counter():

    if not login_required():
        return redirect(url_for("login"))

    result = None

    if request.method == "POST":

        text = request.form.get("text", "")

        words = len(text.split())
        characters = len(text)
        characters_no_spaces = len("".join(text.split()))
        lines = len(text.splitlines()) if text else 0

        sentences = len([
            s
            for s in text.replace("!", ".").replace("?", ".").split(".")
            if s.strip()
        ])

        result = {
            "words": words,
            "characters": characters,
            "characters_no_spaces": characters_no_spaces,
            "lines": lines,
            "sentences": sentences
        }

        add_history("Text - Word Counter", "word_counter")

    return render_template(
        "word_counter.html",
        name=session["user_name"],
        result=result
    )


# ============================================================
# 2. TEXT FORMATTER
# ============================================================

@app.route("/text-formatter", methods=["GET", "POST"])
def text_formatter():

    if not login_required():
        return redirect(url_for("login"))

    formatted_text = None

    if request.method == "POST":

        text = request.form.get("text", "")

        formatted_text = "\n".join(
            line.strip()
            for line in text.splitlines()
        )

        add_history("Text - Text Formatter", "text_formatter")

    return render_template(
        "text_formatter.html",
        name=session["user_name"],
        formatted_text=formatted_text
    )


# ============================================================
# 3. CASE CONVERTER
# ============================================================

@app.route("/case-converter", methods=["GET", "POST"])
def case_converter():

    if not login_required():
        return redirect(url_for("login"))

    converted_text = None

    if request.method == "POST":

        text = request.form.get("text", "")
        case_type = request.form.get("case_type", "upper")

        if case_type == "upper":
            converted_text = text.upper()

        elif case_type == "lower":
            converted_text = text.lower()

        elif case_type == "title":
            converted_text = text.title()

        elif case_type == "sentence":
            converted_text = text.capitalize()

        else:
            converted_text = text

        add_history("Text - Case Converter", "case_converter")

    return render_template(
        "case_converter.html",
        name=session["user_name"],
        converted_text=converted_text
    )


# ============================================================
# 4. REMOVE DUPLICATE LINES
# ============================================================

@app.route("/remove-duplicate-lines", methods=["GET", "POST"])
def remove_duplicate_lines():

    if not login_required():
        return redirect(url_for("login"))

    cleaned_text = None

    if request.method == "POST":

        text = request.form.get("text", "")

        seen = set()
        lines = []

        for line in text.splitlines():

            stripped = line.strip()

            if stripped and stripped not in seen:
                seen.add(stripped)
                lines.append(stripped)

        cleaned_text = "\n".join(lines)

        add_history(
            "Text - Remove Duplicate Lines",
            "remove_duplicate_lines"
        )

    return render_template(
        "remove_duplicate_lines.html",
        name=session["user_name"],
        cleaned_text=cleaned_text
    )


# ============================================================
# 5. TEXT CLEANER
# ============================================================

@app.route("/text-cleaner", methods=["GET", "POST"])
def text_cleaner():

    if not login_required():
        return redirect(url_for("login"))

    cleaned_text = None

    if request.method == "POST":

        text = request.form.get("text", "")

        lines = [
            " ".join(line.split())
            for line in text.splitlines()
            if line.strip()
        ]

        cleaned_text = "\n".join(lines)

        add_history("Text - Text Cleaner", "text_cleaner")

    return render_template(
        "text_cleaner.html",
        name=session["user_name"],
        cleaned_text=cleaned_text
    )


# ============================================================
# 6. FIND & REPLACE
# ============================================================

@app.route("/find-replace", methods=["GET", "POST"])
def find_replace():

    if not login_required():
        return redirect(url_for("login"))

    result_text = None

    if request.method == "POST":

        text = request.form.get("text", "")
        find_text = request.form.get("find_text", "")
        replace_text = request.form.get("replace_text", "")

        if find_text:
            result_text = text.replace(find_text, replace_text)
        else:
            result_text = text

        add_history("Text - Find & Replace", "find_replace")

    return render_template(
        "find_replace.html",
        name=session["user_name"],
        result_text=result_text
    )


# ============================================================
# 7. TEXT TO PDF
# ============================================================

@app.route("/text-to-pdf", methods=["GET", "POST"])
def text_to_pdf():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        text = request.form.get("text", "")

        if not text.strip():
            flash("Please enter some text.")
            return redirect(url_for("text_to_pdf"))

        output_folder = get_output_folder()

        output_path = os.path.join(
            output_folder,
            "text_document.pdf"
        )

        document = fitz.open()
        page = document.new_page()

        rect = fitz.Rect(
            50,
            50,
            page.rect.width - 50,
            page.rect.height - 50
        )

        page.insert_textbox(
            rect,
            text,
            fontsize=12,
            fontname="helv"
        )

        document.save(output_path)
        document.close()

        add_history("Text - Text to PDF", "text_to_pdf")

        return redirect(url_for("download_text_pdf"))

    return render_template(
        "text_to_pdf.html",
        name=session["user_name"]
    )


@app.route("/download-text-pdf")
def download_text_pdf():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "text_document.pdf",
        "CloudNest_Text_Document.pdf"
    )


# ============================================================
# 8. TEXT TO WORD
# ============================================================

@app.route("/text-to-word", methods=["GET", "POST"])
def text_to_word():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":

        text = request.form.get("text", "")

        if not text.strip():
            flash("Please enter some text.")
            return redirect(url_for("text_to_word"))

        document = Document()

        for line in text.splitlines():
            document.add_paragraph(line)

        output_path = os.path.join(
            get_output_folder(),
            "text_document.docx"
        )

        document.save(output_path)

        add_history("Text - Text to Word", "text_to_word")

        return redirect(url_for("download_text_word"))

    return render_template(
        "text_to_word.html",
        name=session["user_name"]
    )


@app.route("/download-text-word")
def download_text_word():

    if not login_required():
        return redirect(url_for("login"))

    return send_output_file(
        "text_document.docx",
        "CloudNest_Text_Document.docx"
    )


# ============================================================
# DEVELOPER TOOLS PAGE
# ============================================================

@app.route("/developer-tools")
def developer_tools():

    if not login_required():
        return redirect(url_for("login"))

    return render_template(
        "developer_tools.html",
        name=session["user_name"]
    )


# ============================================================
# 1. JSON FORMATTER & VALIDATOR
# ============================================================

@app.route("/json-formatter", methods=["GET", "POST"])
def json_formatter():

    if not login_required():
        return redirect(url_for("login"))

    formatted_json = None
    error = None

    if request.method == "POST":

        text = request.form.get("json_text", "")

        try:
            data = json.loads(text)

            formatted_json = json.dumps(
                data,
                indent=4,
                ensure_ascii=False
            )

            add_history(
                "Developer - JSON Formatter",
                "json_formatter"
            )

        except Exception as exc:
            error = f"Invalid JSON: {exc}"

    return render_template(
        "json_formatter.html",
        name=session["user_name"],
        formatted_json=formatted_json,
        error=error
    )


# ============================================================
# 2. CODE FORMATTER
# ============================================================

@app.route("/code-formatter", methods=["GET", "POST"])
def code_formatter():

    if not login_required():
        return redirect(url_for("login"))

    formatted_code = None

    if request.method == "POST":

        code = request.form.get("code", "")

        language = request.form.get(
            "language",
            "python"
        )

        lines = []
        indent = 0

        for raw_line in code.splitlines():

            line = raw_line.strip()

            if not line:
                if lines and lines[-1] != "":
                    lines.append("")
                continue

            if language in ("javascript", "java", "c", "cpp", "css"):

                if line.startswith("}"):
                    indent = max(0, indent - 1)

                lines.append(
                    "    " * indent + line
                )

                if line.endswith("{"):
                    indent += 1

            else:

                if line.startswith(
                    ("return ", "break", "continue", "pass", "raise ")
                ):
                    indent = max(0, indent)

                lines.append(
                    "    " * indent + line
                )

                if line.endswith(":"):
                    indent += 1

        formatted_code = "\n".join(lines)

        add_history(
            "Developer - Code Formatter",
            "code_formatter"
        )

    return render_template(
        "code_formatter.html",
        name=session["user_name"],
        formatted_code=formatted_code
    )


# ============================================================
# 3. BASE64 ENCODER / DECODER
# ============================================================

@app.route("/base64-tool", methods=["GET", "POST"])
def base64_tool():

    if not login_required():
        return redirect(url_for("login"))

    result = None
    error = None

    if request.method == "POST":

        text = request.form.get("text", "")

        operation = request.form.get(
            "operation",
            "encode"
        )

        try:

            if operation == "decode":

                result = base64.b64decode(
                    text,
                    validate=True
                ).decode("utf-8")

            else:

                result = base64.b64encode(
                    text.encode("utf-8")
                ).decode("utf-8")

            add_history(
                "Developer - Base64 Encoder / Decoder",
                "base64_tool"
            )

        except Exception:
            error = "Invalid Base64 input."

    return render_template(
        "base64_tool.html",
        name=session["user_name"],
        result=result,
        error=error
    )


# ============================================================
# 4. URL ENCODER / DECODER
# ============================================================

@app.route("/url-tool", methods=["GET", "POST"])
def url_tool():

    if not login_required():
        return redirect(url_for("login"))

    result = None

    if request.method == "POST":

        text = request.form.get("text", "")

        operation = request.form.get(
            "operation",
            "encode"
        )

        if operation == "decode":
            result = urllib.parse.unquote(text)

        else:
            result = urllib.parse.quote(
                text,
                safe=""
            )

        add_history(
            "Developer - URL Encoder / Decoder",
            "url_tool"
        )

    return render_template(
        "url_tool.html",
        name=session["user_name"],
        result=result
    )


# ============================================================
# 5. HTML ENTITY ENCODER / DECODER
# ============================================================

@app.route("/html-entity-tool", methods=["GET", "POST"])
def html_entity_tool():

    if not login_required():
        return redirect(url_for("login"))

    result = None

    if request.method == "POST":

        text = request.form.get("text", "")

        operation = request.form.get(
            "operation",
            "encode"
        )

        if operation == "decode":
            result = html.unescape(text)

        else:
            result = html.escape(
                text,
                quote=True
            )

        add_history(
            "Developer - HTML Entity Encoder / Decoder",
            "html_entity_tool"
        )

    return render_template(
        "html_entity_tool.html",
        name=session["user_name"],
        result=result
    )


# ============================================================
# 6. UUID GENERATOR
# ============================================================

@app.route("/uuid-generator", methods=["GET", "POST"])
def uuid_generator():

    if not login_required():
        return redirect(url_for("login"))

    generated_uuid = None

    if request.method == "POST":

        count = request.form.get(
            "count",
            1,
            type=int
        )

        count = max(1, min(count, 20))

        generated_uuid = "\n".join(
            str(uuid.uuid4())
            for _ in range(count)
        )

        add_history(
            "Developer - UUID Generator",
            "uuid_generator"
        )

    return render_template(
        "uuid_generator.html",
        name=session["user_name"],
        generated_uuid=generated_uuid
    )


# ============================================================
# 7. HASH GENERATOR
# ============================================================

@app.route("/hash-generator", methods=["GET", "POST"])
def hash_generator():

    if not login_required():
        return redirect(url_for("login"))

    result = None

    if request.method == "POST":

        text = request.form.get("text", "")

        algorithm = request.form.get(
            "algorithm",
            "sha256"
        ).lower()

        allowed_algorithms = {
            "md5",
            "sha1",
            "sha256",
            "sha512"
        }

        if algorithm not in allowed_algorithms:
            algorithm = "sha256"

        result = hashlib.new(
            algorithm,
            text.encode("utf-8")
        ).hexdigest()

        add_history(
            "Developer - Hash Generator",
            "hash_generator"
        )

    return render_template(
        "hash_generator.html",
        name=session["user_name"],
        result=result
    )


# ============================================================
# 8. REGEX TESTER
# ============================================================

@app.route("/regex-tester", methods=["GET", "POST"])
def regex_tester():

    if not login_required():
        return redirect(url_for("login"))

    matches = None
    error = None

    if request.method == "POST":

        pattern = request.form.get("pattern", "")
        test_text = request.form.get("test_text", "")

        try:

            compiled = re.compile(pattern)

            matches = [
                match.group(0)
                for match in compiled.finditer(test_text)
            ]

            add_history(
                "Developer - Regex Tester",
                "regex_tester"
            )

        except re.error as exc:
            error = f"Invalid regular expression: {exc}"

    return render_template(
        "regex_tester.html",
        name=session["user_name"],
        matches=matches,
        error=error
    )

# ============================================================
# AGENTIC AI - CHATBOT + TOOL EXECUTION
# ============================================================

def agent_output_path(filename):
    return os.path.join(get_output_folder(), filename)


def agent_save_text(text, prefix="CloudNest_Agent_Result"):
    filename = f"{prefix}_{uuid.uuid4().hex[:8]}.txt"
    path = agent_output_path(filename)
    with open(path, "w", encoding="utf-8") as output_file:
        output_file.write(text)
    return filename


def agent_get_content(prompt):
    """Extract user-supplied content after a clear prompt separator."""
    text = (prompt or "").strip()
    if not text:
        return ""

    if ":" in text:
        before, after = text.split(":", 1)
        if before.strip() and after.strip():
            return after.strip()

    for separator in ("=>", "|", "\n"):
        if separator in text:
            before, after = text.split(separator, 1)
            if before.strip() and after.strip():
                return after.strip()

    return text



def agent_add_message(role, content, filename=None, download_name=None):
    messages = session.get("agent_messages", [])
    messages.append({
        "role": role,
        "content": content,
        "filename": filename,
        "download_name": download_name
    })
    session["agent_messages"] = messages[-20:]


def agent_create_pdf_from_text(text):
    filename = f"CloudNest_Agent_{uuid.uuid4().hex[:8]}.pdf"
    path = agent_output_path(filename)
    document = fitz.open()
    page = document.new_page()
    rect = fitz.Rect(50, 50, page.rect.width - 50, page.rect.height - 50)
    page.insert_textbox(rect, text, fontsize=12, fontname="helv")
    document.save(path)
    document.close()
    return filename


def agent_create_docx_from_text(text):
    filename = f"CloudNest_Agent_{uuid.uuid4().hex[:8]}.docx"
    path = agent_output_path(filename)
    document = Document()
    for line in text.splitlines() or [text]:
        document.add_paragraph(line)
    document.save(path)
    return filename



def agent_detect_task(prompt):
    """Identify one of the 33 locally supported CloudNest Agent tools."""
    p = re.sub(r"\s+", " ", (prompt or "").lower()).strip()
    if not p:
        return None

    def has(pattern):
        return re.search(pattern, p, re.I) is not None

    # PDF tools and directional conversions.
    if has(r"\b(?:merge|combine|join)\b") and has(r"\bpdfs?\b"):
        return "merge_pdf"
    if has(r"\b(?:split|separate|divide|extract)\b") and has(r"\bpdf\b"):
        return "split_pdf"
    if has(r"\b(?:compress|shrink|reduce|optimi[sz]e)\b") and has(r"\bpdf\b"):
        return "compress_pdf"
    if has(r"\bpdf\b") and has(r"\b(?:to|into|as)\s+(?:an?\s+)?(?:images?|pictures?|photos?|jpe?g|png)\b"):
        return "pdf_to_image"
    if has(r"\b(?:word|docx?)\b.*\bto\b.*\bpdf\b") or has(r"\bpdf\s+from\s+(?:a\s+)?word\b"):
        return "word_to_pdf"
    if has(r"\bpdf\b.*\bto\b.*\b(?:word|docx?|editable\s+document)\b"):
        return "pdf_to_word"
    if has(r"\b(?:image|images|photo|photos|picture|pictures)\b.*\bto\b.*\bpdf\b") or has(r"\bconvert\b.*\b(?:image|photo|picture)\b.*\bpdf\b"):
        return "image_to_pdf"
    if has(r"\brotate\b.*\bpdf\b") or has(r"\bpdf\b.*\brotate\b") or has(r"\bchange\b.*\bpdf\b.*\borientation\b"):
        return "rotate_pdf"

    # Image tools.
    image_ref = r"\b(?:image|images|photo|photos|picture|pictures|jpg|jpeg|png|webp)\b"
    if has(r"\bresize\b") and has(image_ref):
        return "resize_image"
    if has(r"\b(?:compress|shrink|optimi[sz]e)\b") and has(image_ref):
        return "compress_image"
    if has(r"\b(?:crop|trim)\b") and has(image_ref):
        return "crop_image"
    if has(r"\brotate\b") and has(image_ref):
        return "rotate_image"
    if has(r"\b(?:watermark|stamp)\b"):
        return "watermark_image"
    if has(r"\b(?:ocr|extract|read|recognize|copy)\b") and has(r"\btext\b") and has(image_ref):
        return "image_to_text"
    if has(r"\b(?:grayscale|grey\s*scale|black\s+and\s+white|blur|sharpen|invert|brightness|contrast|autocontrast)\b") or (has(r"\bfilter\b") and has(image_ref)):
        return "image_filter"
    if has(r"\b(?:convert|change|switch|export|save)\b") and has(image_ref) and has(r"\b(?:format|png|jpe?g|webp)\b"):
        return "convert_image"
    if has(r"\b(?:jpe?g|png|webp)\b.*\bto\b.*\b(?:jpe?g|png|webp)\b"):
        return "convert_image"

    # Text tools.
    if has(r"\b(?:count|calculate)\b.*\b(?:words?|characters?|letters?|sentences?)\b") or has(r"\bhow\s+many\s+(?:words?|characters?)\b"):
        return "word_counter"
    if has(r"\b(?:uppercase|lowercase|title\s+case|sentence\s+case|capitalize|change\s+case|convert\s+case)\b"):
        return "case_converter"
    if has(r"\b(?:remove|delete|find|clean)\b.*\b(?:duplicate|repeated)\b") or has(r"\bduplicate\s+lines?\b"):
        return "duplicate_lines"
    if has(r"\b(?:clean|tidy)\b.*\btext\b") or has(r"\bremove\b.*\b(?:extra|unwanted|unnecessary)\s+spaces?\b") or has(r"\bfix\s+spacing\b"):
        return "text_cleaner"
    if has(r"\bfind\s*(?:and|&)\s*replace\b") or has(r"\breplace\b.*\bwith\b"):
        return "find_replace"
    if has(r"\btext\b.*\bto\b.*\bpdf\b") or has(r"\b(?:convert|create|make|save|export)\b.*\btext\b.*\bpdf\b"):
        return "text_to_pdf"
    if has(r"\btext\b.*\bto\b.*\b(?:word|docx)\b") or has(r"\b(?:convert|create|make|save|export)\b.*\btext\b.*\b(?:word|docx)\b"):
        return "text_to_word"
    if has(r"\b(?:format|organize|align)\b.*\btext\b") or has(r"\btext\s+formatter\b"):
        return "text_formatter"

    # Developer tools.
    if has(r"\bjson\b") and has(r"\b(?:format|formatter|pretty|beautify|indent|validate|readable|organize|clean)\b"):
        return "json_formatter"
    if has(r"\bcode\b") and has(r"\b(?:format|formatter|beautify|indent|readable|clean)\b"):
        return "code_formatter"
    if has(r"\bbase\s*64\b") or has(r"\bencode\b.*\btext\b.*\bbase64\b") or has(r"\bdecode\b.*\bbase64\b"):
        return "base64"
    if has(r"\burl\b") and has(r"\b(?:encode|decode|encoder|decoder|convert)\b"):
        return "url_tool"
    if has(r"\bhtml\b") and has(r"\b(?:entity|entities|encode|decode|escape|unescape)\b"):
        return "html_entity"
    if has(r"\buuid\b") or has(r"\bunique\s+(?:id|identifier)\b"):
        return "uuid"
    if has(r"\b(?:hash|sha256|sha512|sha1|md5)\b"):
        return "hash"
    if has(r"\bregex\b|\bregular\s+expression\b"):
        return "regex"

    # Cloud Workspace.
    if has(r"\bworkspace\b") and has(r"\b(?:upload|save|store|keep|add)\b"):
        return "workspace"

    return None



def agent_run_task(prompt, uploaded_files):
    """Run the locally implemented CloudNest tools from the AI Agent."""

    import os
    import re
    import uuid
    import zipfile
    import shutil
    import subprocess
    import base64
    import hashlib
    import html
    import urllib.parse
    from io import BytesIO

    uploaded_files = uploaded_files or []
    prompt_lower = (prompt or "").lower()
    task = agent_detect_task(prompt)

    if not task:
        return (
            "I could not identify the requested CloudNest tool. "
            "Please mention a PDF, image, text, developer, or workspace task.",
            None,
            None
        )

    def get_pdf():
        return next(
            (f for f in uploaded_files
             if f and f.filename and f.filename.lower().endswith(".pdf")),
            None
        )

    def get_image():
        return next(
            (f for f in uploaded_files
             if f and f.filename and allowed_image(f.filename)),
            None
        )

    def save_bytes(prefix, extension, data):
        filename = f"{prefix}_{uuid.uuid4().hex[:8]}.{extension}"
        with open(agent_output_path(filename), "wb") as output_file:
            output_file.write(data)
        return filename

    # ---------------- PDF TOOLS ----------------

    if task == "merge_pdf":
        pdf_files = [
            f for f in uploaded_files
            if f and f.filename and f.filename.lower().endswith(".pdf")
        ]
        if len(pdf_files) < 2:
            return ("Please upload at least two PDF files to merge.", "Merge PDF", None)
        try:
            writer = PdfWriter()
            for uploaded in pdf_files:
                reader = PdfReader(BytesIO(uploaded.read()))
                for page in reader.pages:
                    writer.add_page(page)
            filename = f"CloudNest_Merged_{uuid.uuid4().hex[:8]}.pdf"
            with open(agent_output_path(filename), "wb") as output_file:
                writer.write(output_file)
            return (f"Done! I merged {len(pdf_files)} PDF files successfully.",
                    "Merge PDF", filename)
        except Exception as error:
            print("Agent Merge PDF error:", error)
            return ("Unable to merge these PDF files. Please check that they are valid PDFs.",
                    "Merge PDF", None)

    if task == "split_pdf":
        pdf_file = get_pdf()
        if not pdf_file:
            return ("Please upload the PDF you want me to split.", "Split PDF", None)
        try:
            reader = PdfReader(BytesIO(pdf_file.read()))
            numbers = [int(n) for n in re.findall(r"\d+", prompt)]
            total_pages = len(reader.pages)

            if len(numbers) >= 2:
                start_page, end_page = numbers[-2], numbers[-1]
                if start_page < 1 or end_page < start_page or end_page > total_pages:
                    return (f"Please provide a valid page range. This PDF has {total_pages} pages.",
                            "Split PDF", None)
                writer = PdfWriter()
                for page_index in range(start_page - 1, end_page):
                    writer.add_page(reader.pages[page_index])
                filename = f"CloudNest_Split_{uuid.uuid4().hex[:8]}.pdf"
                with open(agent_output_path(filename), "wb") as output_file:
                    writer.write(output_file)
                return (f"Done! I extracted pages {start_page}–{end_page} successfully.",
                        "Split PDF", filename)

            if len(numbers) == 1:
                page_number = numbers[0]
                if page_number < 1 or page_number > total_pages:
                    return (f"Please choose a page between 1 and {total_pages}.",
                            "Split PDF", None)
                writer = PdfWriter()
                writer.add_page(reader.pages[page_number - 1])
                filename = f"CloudNest_Split_Page_{uuid.uuid4().hex[:8]}.pdf"
                with open(agent_output_path(filename), "wb") as output_file:
                    writer.write(output_file)
                return (f"Done! I extracted page {page_number} successfully.",
                        "Split PDF", filename)

            filename = f"CloudNest_Split_Pages_{uuid.uuid4().hex[:8]}.zip"
            zip_path = agent_output_path(filename)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for page_index, page in enumerate(reader.pages, start=1):
                    writer = PdfWriter()
                    writer.add_page(page)
                    page_buffer = BytesIO()
                    writer.write(page_buffer)
                    archive.writestr(f"page_{page_index}.pdf", page_buffer.getvalue())
            return (f"Done! I split the PDF into {total_pages} separate page files.",
                    "Split PDF", filename)
        except Exception as error:
            print("Agent Split PDF error:", error)
            return ("Unable to split this PDF.", "Split PDF", None)

    if task == "compress_pdf":
        pdf_file = get_pdf()
        if not pdf_file:
            return ("Please upload the PDF you want me to compress.", "Compress PDF", None)
        try:
            original_data = pdf_file.read()
            output_stream = BytesIO()
            pdf = pikepdf.Pdf.open(BytesIO(original_data))
            pdf.save(
                output_stream,
                compress_streams=True,
                recompress_flate=True,
                object_stream_mode=pikepdf.ObjectStreamMode.generate
            )
            pdf.close()
            compressed_data = output_stream.getvalue()
            if len(compressed_data) >= len(original_data):
                compressed_data = original_data
            filename = save_bytes("CloudNest_Compressed_PDF", "pdf", compressed_data)
            return ("Done! I compressed your PDF successfully.",
                    "Compress PDF", filename)
        except Exception as error:
            print("Agent Compress PDF error:", error)
            return ("Unable to compress this PDF. Please try another PDF.",
                    "Compress PDF", None)

    if task == "pdf_to_image":
        pdf_file = get_pdf()
        if not pdf_file:
            return ("Please upload the PDF you want converted into images.", "PDF → Image", None)
        try:
            document = fitz.open(stream=pdf_file.read(), filetype="pdf")
            filename = f"CloudNest_PDF_Images_{uuid.uuid4().hex[:8]}.zip"
            zip_path = agent_output_path(filename)
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
                for page_index in range(len(document)):
                    page = document.load_page(page_index)
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    archive.writestr(f"page_{page_index + 1}.png", pixmap.tobytes("png"))
            document.close()
            return ("Done! I converted every PDF page into PNG images and packed them into a ZIP file.",
                    "PDF → Image", filename)
        except Exception as error:
            print("Agent PDF to Image error:", error)
            return ("Unable to convert this PDF into images.", "PDF → Image", None)

    if task == "image_to_pdf":
        image_files = [
            f for f in uploaded_files
            if f and f.filename and allowed_image(f.filename)
        ]
        if not image_files:
            return ("Please upload one or more images to convert into a PDF.", "Image → PDF", None)
        try:
            images = []
            for uploaded in image_files:
                image = Image.open(BytesIO(uploaded.read()))
                if image.mode != "RGB":
                    image = image.convert("RGB")
                images.append(image.copy())
                image.close()
            filename = f"CloudNest_Images_to_PDF_{uuid.uuid4().hex[:8]}.pdf"
            output_path = agent_output_path(filename)
            images[0].save(
                output_path, "PDF", resolution=100.0,
                save_all=True, append_images=images[1:]
            )
            for image in images:
                image.close()
            return (f"Done! I converted {len(image_files)} image(s) into one PDF.",
                    "Image → PDF", filename)
        except Exception as error:
            print("Agent Image to PDF error:", error)
            return ("Unable to convert these images into a PDF.", "Image → PDF", None)

    if task == "pdf_to_word":
        pdf_file = get_pdf()
        if not pdf_file:
            return ("Please upload the PDF you want converted into Word.", "PDF → Word", None)
        try:
            reader = PdfReader(BytesIO(pdf_file.read()))
            document = Document()
            for page_index, page in enumerate(reader.pages):
                page_text = page.extract_text() or ""
                for line in page_text.splitlines():
                    if line.strip():
                        document.add_paragraph(line.strip())
                if page_index < len(reader.pages) - 1:
                    document.add_page_break()
            filename = f"CloudNest_PDF_to_Word_{uuid.uuid4().hex[:8]}.docx"
            document.save(agent_output_path(filename))
            return ("Done! I converted your PDF into a Word document.",
                    "PDF → Word", filename)
        except Exception as error:
            print("Agent PDF to Word error:", error)
            return ("Unable to convert this PDF into Word.", "PDF → Word", None)

    if task == "word_to_pdf":
        word_file = next(
            (f for f in uploaded_files
             if f and f.filename and f.filename.lower().endswith((".doc", ".docx"))),
            None
        )
        if not word_file:
            return ("Please upload a Word document (.doc or .docx) to convert.", "Word → PDF", None)
        try:
            libreoffice = shutil.which("soffice")
            if not libreoffice:
                program_files = os.environ.get("PROGRAMFILES", r"C:\Program Files")
                candidate = os.path.join(program_files, "LibreOffice", "program", "soffice.exe")
                if os.path.isfile(candidate):
                    libreoffice = candidate
            if not libreoffice:
                return ("LibreOffice is required for Word-to-PDF conversion. Please install LibreOffice and try again.",
                        "Word → PDF", None)

            input_folder = os.path.join(get_output_folder(), "agent_word_input")
            conversion_folder = os.path.join(get_output_folder(), "agent_word_converted")
            os.makedirs(input_folder, exist_ok=True)
            os.makedirs(conversion_folder, exist_ok=True)
            safe_stem = re.sub(r"[^A-Za-z0-9._-]", "_",
                               os.path.splitext(os.path.basename(word_file.filename))[0]) or "document"
            extension = os.path.splitext(word_file.filename)[1].lower()
            input_name = f"{safe_stem}_{uuid.uuid4().hex[:8]}{extension}"
            input_path = os.path.join(input_folder, input_name)
            with open(input_path, "wb") as input_file:
                input_file.write(word_file.read())
            subprocess.run(
                [libreoffice, "--headless", "--convert-to", "pdf",
                 "--outdir", conversion_folder, input_path],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                timeout=120
            )
            converted_path = os.path.join(
                conversion_folder, os.path.splitext(input_name)[0] + ".pdf"
            )
            if not os.path.isfile(converted_path):
                return ("Word-to-PDF conversion did not produce an output file.",
                        "Word → PDF", None)
            filename = f"CloudNest_Word_to_PDF_{uuid.uuid4().hex[:8]}.pdf"
            shutil.copy2(converted_path, agent_output_path(filename))
            return ("Done! I converted your Word document into a PDF.",
                    "Word → PDF", filename)
        except Exception as error:
            print("Agent Word to PDF error:", error)
            return ("Unable to convert this Word document. Check that LibreOffice is installed correctly.",
                    "Word → PDF", None)

    if task == "rotate_pdf":
        pdf_file = get_pdf()
        if not pdf_file:
            return ("Please upload the PDF you want me to rotate.", "Rotate PDF", None)
        try:
            degrees = next((n for n in (90, 180, 270) if re.search(rf"\b{n}\b", prompt)), 90)
            reader = PdfReader(BytesIO(pdf_file.read()))
            writer = PdfWriter()
            for page in reader.pages:
                page.rotate(degrees)
                writer.add_page(page)
            filename = f"CloudNest_Rotated_PDF_{uuid.uuid4().hex[:8]}.pdf"
            with open(agent_output_path(filename), "wb") as output_file:
                writer.write(output_file)
            return (f"Done! I rotated every PDF page by {degrees} degrees.",
                    "Rotate PDF", filename)
        except Exception as error:
            print("Agent Rotate PDF error:", error)
            return ("Unable to rotate this PDF.", "Rotate PDF", None)

    # ---------------- IMAGE TOOLS ----------------

    image_file = get_image()
    image_tasks = {
        "resize_image", "compress_image", "convert_image", "crop_image",
        "rotate_image", "image_to_text", "watermark_image", "image_filter"
    }
    if task in image_tasks and not image_file:
        return ("Please upload the image you want me to process.",
                task.replace("_", " ").title(), None)

    if task == "resize_image":
        try:
            dimensions = re.search(r"(\d{1,5})\s*(?:x|×|by)\s*(\d{1,5})", prompt, re.I)
            numbers = [int(n) for n in re.findall(r"\d+", prompt)]
            if dimensions:
                width, height = int(dimensions.group(1)), int(dimensions.group(2))
            elif len(numbers) >= 2:
                width, height = numbers[-2], numbers[-1]
            else:
                return ("Please specify width and height, for example: resize image to 500 x 500.",
                        "Resize Image", None)
            if not (1 <= width <= 12000 and 1 <= height <= 12000):
                return ("Please choose dimensions between 1 and 12000 pixels.",
                        "Resize Image", None)
            with Image.open(BytesIO(image_file.read())) as original:
                resized = original.resize((width, height), Image.Resampling.LANCZOS)
                filename = f"CloudNest_Resized_Image_{uuid.uuid4().hex[:8]}.jpg"
                resized.convert("RGB").save(agent_output_path(filename), "JPEG",
                                            quality=95, optimize=True)
            return (f"Done! I resized the image to {width} × {height} pixels.",
                    "Resize Image", filename)
        except Exception as error:
            print("Agent Resize Image error:", error)
            return ("Unable to resize this image.", "Resize Image", None)

    if task == "compress_image":
        try:
            numbers = [int(n) for n in re.findall(r"\d+", prompt)]
            quality = next((n for n in numbers if 10 <= n <= 95), 75)
            with Image.open(BytesIO(image_file.read())) as original:
                filename = f"CloudNest_Compressed_Image_{uuid.uuid4().hex[:8]}.jpg"
                original.convert("RGB").save(
                    agent_output_path(filename), "JPEG",
                    quality=quality, optimize=True, progressive=True
                )
            return (f"Done! Your image has been compressed using {quality}% quality.",
                    "Compress Image", filename)
        except Exception as error:
            print("Agent Compress Image error:", error)
            return ("Unable to compress this image.", "Compress Image", None)

    if task == "convert_image":
        try:
            fmt = next((x.upper() for x in ("png", "jpg", "jpeg", "webp")
                        if re.search(rf"\b{x}\b", prompt_lower)), "PNG")
            save_format = "JPEG" if fmt in ("JPG", "JPEG") else fmt
            extension = "jpg" if save_format == "JPEG" else save_format.lower()
            with Image.open(BytesIO(image_file.read())) as original:
                converted = original.convert("RGB") if save_format == "JPEG" else original.copy()
                filename = f"CloudNest_Converted_Image_{uuid.uuid4().hex[:8]}.{extension}"
                converted.save(agent_output_path(filename), save_format)
                converted.close()
            return (f"Done! I converted your image to {save_format}.",
                    "Convert Image", filename)
        except Exception as error:
            print("Agent Convert Image error:", error)
            return ("Unable to convert this image.", "Convert Image", None)

    if task == "crop_image":
        try:
            nums = [int(n) for n in re.findall(r"\d+", prompt)]
            if len(nums) < 4:
                return ("Please provide crop coordinates: left, top, right, bottom.",
                        "Crop Image", None)
            left, top, right, bottom = nums[-4:]
            with Image.open(BytesIO(image_file.read())) as original:
                if (left < 0 or top < 0 or right <= left or bottom <= top
                        or right > original.width or bottom > original.height):
                    return (f"Invalid crop coordinates. Image size: {original.width} × {original.height}.",
                            "Crop Image", None)
                cropped = original.crop((left, top, right, bottom))
                filename = f"CloudNest_Cropped_Image_{uuid.uuid4().hex[:8]}.png"
                cropped.save(agent_output_path(filename), "PNG")
                cropped.close()
            return ("Done! I cropped the image using the coordinates you provided.",
                    "Crop Image", filename)
        except Exception as error:
            print("Agent Crop Image error:", error)
            return ("Unable to crop this image.", "Crop Image", None)

    if task == "rotate_image":
        try:
            degrees = next((n for n in (90, 180, 270) if re.search(rf"\b{n}\b", prompt)), 90)
            with Image.open(BytesIO(image_file.read())) as original:
                rotated = original.rotate(degrees, expand=True)
                filename = f"CloudNest_Rotated_Image_{uuid.uuid4().hex[:8]}.png"
                rotated.save(agent_output_path(filename), "PNG")
                rotated.close()
            return (f"Done! I rotated the image by {degrees} degrees.",
                    "Rotate Image", filename)
        except Exception as error:
            print("Agent Rotate Image error:", error)
            return ("Unable to rotate this image.", "Rotate Image", None)

    if task == "image_to_text":
        try:
            with Image.open(BytesIO(image_file.read())) as original:
                extracted = pytesseract.image_to_string(original)
            filename = agent_save_text(extracted, "CloudNest_Extracted_Text")
            return ("Done! I extracted the text from your image and saved it as a text file.",
                    "Image → Text", filename)
        except Exception as error:
            print("Agent Image to Text error:", error)
            return ("Unable to extract text. Please check that Tesseract OCR is installed.",
                    "Image → Text", None)

    if task == "watermark_image":
        watermark_match = re.search(
            r"\b(?:saying|reading|called|text(?:\s+of)?)\s+(.+?)"
            r"(?:\s+to\s+(?:this|the)\s+(?:image|photo|picture)|$)",
            prompt, re.I | re.S
        )
        watermark = watermark_match.group(1).strip().strip("\\\"'.,!?") if watermark_match else "CloudNest"
        if not watermark or len(watermark) > 100:
            watermark = "CloudNest"
        try:
            with Image.open(BytesIO(image_file.read())) as original:
                base = original.convert("RGBA")
                overlay = Image.new("RGBA", base.size, (255, 255, 255, 0))
                draw = ImageDraw.Draw(overlay)
                try:
                    font = ImageFont.truetype("arial.ttf", 36)
                except Exception:
                    font = ImageFont.load_default()
                bbox = draw.textbbox((0, 0), watermark, font=font)
                x = max(10, base.width - (bbox[2] - bbox[0]) - 30)
                y = max(10, base.height - (bbox[3] - bbox[1]) - 30)
                draw.text((x, y), watermark, font=font, fill=(255, 255, 255, 150))
                result = Image.alpha_composite(base, overlay)
                filename = f"CloudNest_Watermarked_Image_{uuid.uuid4().hex[:8]}.png"
                result.save(agent_output_path(filename), "PNG")
                base.close()
                overlay.close()
                result.close()
            return (f"Done! I added the watermark '{watermark}'.",
                    "Add Watermark", filename)
        except Exception as error:
            print("Agent Watermark error:", error)
            return ("Unable to add a watermark to this image.", "Add Watermark", None)

    if task == "image_filter":
        try:
            with Image.open(BytesIO(image_file.read())) as original:
                if "blur" in prompt_lower:
                    result = original.filter(ImageFilter.GaussianBlur(radius=3))
                elif "sharpen" in prompt_lower:
                    result = original.filter(ImageFilter.SHARPEN)
                elif "edge" in prompt_lower:
                    result = original.filter(ImageFilter.FIND_EDGES)
                elif "brightness" in prompt_lower:
                    result = ImageEnhance.Brightness(original).enhance(1.3)
                elif "contrast" in prompt_lower:
                    result = ImageEnhance.Contrast(original).enhance(1.4)
                elif "invert" in prompt_lower:
                    result = ImageOps.invert(original.convert("RGB"))
                elif "auto" in prompt_lower:
                    result = ImageOps.autocontrast(original.convert("RGB"))
                else:
                    result = ImageOps.grayscale(original)
                filename = f"CloudNest_Filtered_Image_{uuid.uuid4().hex[:8]}.png"
                result.save(agent_output_path(filename), "PNG")
                result.close()
            return ("Done! I applied the requested image filter.",
                    "Image Filters", filename)
        except Exception as error:
            print("Agent Image Filter error:", error)
            return ("Unable to apply this image filter.", "Image Filters", None)

    # ---------------- TEXT AND DEVELOPER TOOLS ----------------

    content = agent_get_content(prompt)
    if not content:
        content = prompt.strip()

    if task == "word_counter":
        words = len(content.split())
        characters = len(content)
        no_spaces = len("".join(content.split()))
        line_count = len(content.splitlines()) if content else 0
        sentence_count = len([
            part for part in re.split(r"[.!?]+", content) if part.strip()
        ])
        result = (
            f"Words: {words}\nCharacters: {characters}\n"
            f"Characters (without spaces): {no_spaces}\n"
            f"Lines: {line_count}\nSentences: {sentence_count}"
        )
        filename = agent_save_text(result, "CloudNest_Word_Count")
        return (f"Done! Your text contains {words} words. I saved the complete count.",
                "Word Counter", filename)

    if task == "text_formatter":
        result = "\n".join(line.strip() for line in content.splitlines()).strip()
        filename = agent_save_text(result, "CloudNest_Formatted_Text")
        return ("Done! I formatted your text and saved the result.",
                "Text Formatter", filename)

    if task == "case_converter":
        if "lower" in prompt_lower:
            result = content.lower()
        elif "title" in prompt_lower:
            result = content.title()
        elif "sentence" in prompt_lower:
            result = content.capitalize()
        else:
            result = content.upper()
        filename = agent_save_text(result, "CloudNest_Case_Converted")
        return ("Done! I converted the text case and saved the result.",
                "Case Converter", filename)

    if task == "duplicate_lines":
        seen = set()
        output_lines = []
        for line in content.splitlines():
            value = line.strip()
            if value and value not in seen:
                seen.add(value)
                output_lines.append(value)
        filename = agent_save_text("\n".join(output_lines), "CloudNest_No_Duplicates")
        return ("Done! I removed duplicate lines and saved the cleaned text.",
                "Remove Duplicate Lines", filename)

    if task == "text_cleaner":
        result = "\n".join(
            " ".join(line.split())
            for line in content.splitlines() if line.strip()
        )
        filename = agent_save_text(result, "CloudNest_Cleaned_Text")
        return ("Done! I cleaned the text and saved the result.",
                "Text Cleaner", filename)

    if task == "find_replace":
        command = agent_get_content(prompt).strip()
        command = re.sub(
            r"^\s*find\s*(?:and|&)\s*replace\s+",
            "",
            command,
            flags=re.I
        )
        match = re.match(
            r"replace\s+['\"]?(.+?)['\"]?\s+with\s+['\"]?(.+?)['\"]?"
            r"\s+in\s*[:\-]?\s*(.+)$",
            command, re.I | re.S
        )
        if not match:
            match = re.match(
                r"['\"]?(.+?)['\"]?\s*(?:->|=>)\s*['\"]?(.+?)['\"]?"
                r"\s+in\s*[:\-]?\s*(.+)$",
                command, re.I | re.S
            )
        if not match:
            return (
                "Use this format: Find and replace OLD with NEW in: YOUR TEXT.",
                "Find & Replace", None
            )
        old_value = match.group(1).strip().strip("\"'")
        new_value = match.group(2).strip().strip("\"'")
        source_text = match.group(3).strip()
        if not old_value:
            return ("Please specify the text to find.", "Find & Replace", None)
        result = source_text.replace(old_value, new_value)
        filename = agent_save_text(result, "CloudNest_Find_Replace")
        return ("Done! I performed the find-and-replace operation.",
                "Find & Replace", filename)

    if task == "text_to_pdf":
        if not content.strip():
            return ("Please provide the text you want converted into a PDF.",
                    "Text → PDF", None)
        filename = agent_create_pdf_from_text(content)
        return ("Done! I converted your text into a PDF file.",
                "Text → PDF", filename)

    if task == "text_to_word":
        if not content.strip():
            return ("Please provide the text you want converted into Word.",
                    "Text → Word", None)
        filename = agent_create_docx_from_text(content)
        return ("Done! I converted your text into a Word document.",
                "Text → Word", filename)

    if task == "json_formatter":
        try:
            result = json.dumps(json.loads(content), indent=4, ensure_ascii=False)
            filename = agent_save_text(result, "CloudNest_Formatted_JSON")
            return ("Done! I formatted and validated your JSON.",
                    "JSON Formatter", filename)
        except Exception as error:
            return (f"Invalid JSON: {error}", "JSON Formatter", None)

    if task == "code_formatter":
        language = "javascript" if any(
            token in prompt_lower for token in ("javascript", " js ", "java", "css")
        ) else "python"
        output_lines = []
        indent = 0
        for raw_line in content.splitlines():
            line = raw_line.strip()
            if not line:
                if output_lines and output_lines[-1] != "":
                    output_lines.append("")
                continue
            if language == "javascript" and line.startswith("}"):
                indent = max(0, indent - 1)
            output_lines.append("    " * indent + line)
            if language == "javascript" and line.endswith("{"):
                indent += 1
            elif language == "python" and line.endswith(":"):
                indent += 1
        filename = agent_save_text("\n".join(output_lines), "CloudNest_Formatted_Code")
        return ("Done! I applied basic indentation formatting to your code.",
                "Code Formatter", filename)

    if task == "base64":
        try:
            if "decode" in prompt_lower:
                result = base64.b64decode(content, validate=True).decode("utf-8")
            else:
                result = base64.b64encode(content.encode("utf-8")).decode("utf-8")
            filename = agent_save_text(result, "CloudNest_Base64_Result")
            return ("Done! I completed the Base64 operation.",
                    "Base64 Tool", filename)
        except Exception as error:
            return ("Unable to decode this Base64 input. Check that it is valid UTF-8 Base64.",
                    "Base64 Tool", None)

    if task == "url_tool":
        result = urllib.parse.unquote(content) if "decode" in prompt_lower else urllib.parse.quote(content, safe="")
        filename = agent_save_text(result, "CloudNest_URL_Result")
        return ("Done! I completed the URL encoding/decoding operation.",
                "URL Tool", filename)

    if task == "html_entity":
        result = html.unescape(content) if "decode" in prompt_lower else html.escape(content, quote=True)
        filename = agent_save_text(result, "CloudNest_HTML_Entity_Result")
        return ("Done! I completed the HTML entity operation.",
                "HTML Entity Tool", filename)

    if task == "uuid":
        numbers = [int(n) for n in re.findall(r"\d+", prompt)]
        count = max(1, min(numbers[0] if numbers else 1, 100))
        values = [str(uuid.uuid4()) for _ in range(count)]
        result = "\n".join(f"{index + 1}. {value}" for index, value in enumerate(values))
        return (f"Done! Generated {count} UUID(s):\n{result}",
                "UUID Generator", None)

    if task == "hash":
        algorithm = next(
            (name for name in ("sha512", "sha256", "sha1", "md5")
             if re.search(rf"\b{name}\b", prompt_lower)),
            "sha256"
        )
        value_match = re.search(r"\b(?:for|of)\s+(.+)$", prompt, re.I | re.S)
        hash_content = value_match.group(1).strip() if value_match else content
        hash_content = re.sub(r"[.!?]\s*$", "", hash_content)
        result = hashlib.new(algorithm, hash_content.encode("utf-8")).hexdigest()
        filename = agent_save_text(result, "CloudNest_Hash")
        return (f"Done! I generated a {algorithm.upper()} hash.",
                "Hash Generator", filename)

    if task == "regex":
        match = re.search(
            r"\bpattern\s+(.+?)\s+against\s+(?:text\s+)?(.+)$",
            prompt, re.I | re.S
        )
        if not match:
            match = re.search(
                r"\bregex\s+(.+?)\s+against\s+(?:text\s+)?(.+)$",
                prompt, re.I | re.S
            )
        if not match:
            return (
                r"Use this format: Test regex pattern \d+ against text CloudNest123.",
                "Regex Tester", None
            )
        pattern = match.group(1).strip().strip("\"'")
        test_text = match.group(2).strip()
        try:
            found = [item.group(0) for item in re.finditer(pattern, test_text)]
            result = "Matches:\n" + ("\n".join(found) if found else "No matches found.")
            filename = agent_save_text(result, "CloudNest_Regex_Result")
            return (f"Done! I found {len(found)} match(es).",
                    "Regex Tester", filename)
        except re.error as error:
            return (f"Invalid regular expression: {error}", "Regex Tester", None)

    if task == "workspace":
        if not uploaded_files:
            return ("Please upload the file you want me to save in Cloud Workspace.",
                    "Cloud Workspace", None)
        try:
            workspace_folder = get_workspace_folder()
            saved_names = []
            for uploaded in uploaded_files:
                if not uploaded or not uploaded.filename:
                    continue
                original_name = os.path.basename(uploaded.filename)
                safe_name = re.sub(r"[^A-Za-z0-9._ -]", "_", original_name).strip()
                if not safe_name:
                    safe_name = "uploaded_file"
                base_name, extension = os.path.splitext(safe_name)
                destination = os.path.join(workspace_folder, safe_name)
                counter = 1
                while os.path.exists(destination):
                    destination = os.path.join(
                        workspace_folder, f"{base_name}_{counter}{extension}"
                    )
                    counter += 1
                uploaded.save(destination)
                saved_names.append(os.path.basename(destination))
            if not saved_names:
                return ("No valid uploaded files were found.", "Cloud Workspace", None)
            return (f"Done! I saved {len(saved_names)} file(s) in your Cloud Workspace: "
                    + ", ".join(saved_names), "Cloud Workspace", None)
        except Exception as error:
            print("Agent Workspace error:", error)
            return ("Unable to save the uploaded file(s) to Cloud Workspace.",
                    "Cloud Workspace", None)

    return (
        "I detected the task, but this operation is not implemented in the Agent yet.",
        task.replace("_", " ").title(),
        None
    )



# ================= ROTATE PDF =================

@app.route("/rotate-pdf", methods=["GET", "POST"])
def rotate_pdf():
    if not login_required():
        return redirect(url_for("login"))

    if request.method == "POST":
        file = request.files.get("pdf_file")
        rotation = request.form.get("rotation", "90")

        if not file or file.filename == "":
            flash("Please upload a PDF file.")
            return redirect(url_for("rotate_pdf"))

        if not file.filename.lower().endswith(".pdf"):
            flash("Please upload a valid PDF file.")
            return redirect(url_for("rotate_pdf"))

        try:
            rotation = int(rotation)

            if rotation not in [90, 180, 270]:
                flash("Invalid rotation angle.")
                return redirect(url_for("rotate_pdf"))

            reader = PdfReader(BytesIO(file.read()))
            writer = PdfWriter()

            for page in reader.pages:
                page.rotate(rotation)
                writer.add_page(page)

            output_folder = get_output_folder()
            os.makedirs(output_folder, exist_ok=True)

            output_path = os.path.join(
                output_folder, "rotated_document.pdf"
            )

            with open(output_path, "wb") as output_file:
                writer.write(output_file)

            return redirect(url_for("download_rotated_pdf"))

        except Exception as e:
            flash(f"Error rotating PDF: {str(e)}")
            return redirect(url_for("rotate_pdf"))

    return render_template(
        "rotate_pdf.html",
        name=session.get("user_name")
    )


@app.route("/download-rotated-pdf")
def download_rotated_pdf():
    if not login_required():
        return redirect(url_for("login"))
    return send_output_file(
        "rotated_document.pdf",
        "CloudNest_Rotated.pdf"
    )


@app.route("/ai-agent", methods=["GET", "POST"])
def ai_agent():

    if not login_required():
        return redirect(url_for("login"))

    if request.method == "GET":
        session.pop("agent_messages", None)
        session.pop("agent_last_tool", None)

    if request.method == "POST":

        prompt = request.form.get("prompt", "").strip()
        uploaded_files = request.files.getlist("agent_files")

        if not prompt:
            agent_add_message(
                "assistant",
                "Please tell me what you want me to do."
            )

        else:
            agent_add_message("user", prompt)

            # Clear previous tool name
            session.pop("agent_last_tool", None)

            try:
                response, tool, filename = agent_run_task(
                    prompt,
                    uploaded_files
                )

                agent_add_message(
                    "assistant",
                    response,
                    filename,
                    filename
                )

                if tool:
                    session["agent_last_tool"] = tool

            except Exception as exc:

                print("Agent execution error:", exc)

                agent_add_message(
                    "assistant",
                    "I could not complete that task. Please check the uploaded file and try again."
                )

    return render_template(
        "ai_agent.html",
        name=session["user_name"],
        messages=session.get("agent_messages", []),
        last_tool=session.get("agent_last_tool")
    )


@app.route("/ai-agent/download/<path:filename>")
def download_agent_output(filename):

    if not login_required():
        return redirect(url_for("login"))

    safe_filename = os.path.basename(filename)

    file_path = os.path.join(
        get_output_folder(),
        safe_filename
    )

    if not os.path.isfile(file_path):
        flash("Agent output file not found.")
        return redirect(url_for("ai_agent"))

    return send_file(
        file_path,
        as_attachment=True,
        download_name=safe_filename
    )


# ============================================================
# CLOUD WORKSPACE
# ============================================================

def get_workspace_folder():

    user_id = session.get("user_id")

    workspace_folder = os.path.join(
        app.root_path,
        "static",
        "workspace",
        str(user_id)
    )

    os.makedirs(
        workspace_folder,
        exist_ok=True
    )

    return workspace_folder


@app.route(
    "/cloud-workspace",
    methods=["GET", "POST"]
)
def cloud_workspace():

    if not login_required():

        return redirect(
            url_for("login")
        )

    message = None

    if request.method == "POST":

        file = request.files.get(
            "workspace_file"
        )

        if not file or not file.filename:

            flash(
                "Please select a file to upload."
            )

            return redirect(
                url_for("cloud_workspace")
            )

        original_filename = os.path.basename(
            file.filename
        )

        if not original_filename:

            flash(
                "Invalid file name."
            )

            return redirect(
                url_for("cloud_workspace")
            )

        workspace_folder = get_workspace_folder()

        # Keep the original extension while avoiding unsafe paths
        safe_name = re.sub(
            r"[^A-Za-z0-9._ -]",
            "_",
            original_filename
        ).strip()

        if not safe_name:

            safe_name = "uploaded_file"

        file_path = os.path.join(
            workspace_folder,
            safe_name
        )

        # Avoid overwriting an existing workspace file
        if os.path.exists(file_path):

            base_name, extension = os.path.splitext(
                safe_name
            )

            counter = 1

            while os.path.exists(file_path):

                new_name = (
                    f"{base_name}_{counter}{extension}"
                )

                file_path = os.path.join(
                    workspace_folder,
                    new_name
                )

                counter += 1

            safe_name = os.path.basename(
                file_path
            )

        file.save(
            file_path
        )

        message = (
            f"{safe_name} uploaded successfully."
        )

    workspace_folder = get_workspace_folder()

    workspace_files = []

    for filename in sorted(
        os.listdir(workspace_folder)
    ):

        file_path = os.path.join(
            workspace_folder,
            filename
        )

        if os.path.isfile(file_path):

            workspace_files.append(
                {
                    "name": filename,
                    "size": os.path.getsize(
                        file_path
                    )
                }
            )

    return render_template(
        "cloud_workspace.html",
        name=session["user_name"],
        workspace_files=workspace_files,
        message=message
    )


@app.route(
    "/cloud-workspace/download/<path:filename>"
)
def download_workspace_file(filename):

    if not login_required():

        return redirect(
            url_for("login")
        )

    workspace_folder = get_workspace_folder()

    safe_filename = os.path.basename(
        filename
    )

    file_path = os.path.join(
        workspace_folder,
        safe_filename
    )

    if not os.path.isfile(file_path):

        flash(
            "Workspace file not found."
        )

        return redirect(
            url_for("cloud_workspace")
        )

    return send_file(
        file_path,
        as_attachment=True,
        download_name=safe_filename
    )


@app.route(
    "/cloud-workspace/delete/<path:filename>",
    methods=["POST"]
)
def delete_workspace_file(filename):

    if not login_required():

        return redirect(
            url_for("login")
        )

    workspace_folder = get_workspace_folder()

    safe_filename = os.path.basename(
        filename
    )

    file_path = os.path.join(
        workspace_folder,
        safe_filename
    )

    if os.path.isfile(file_path):

        os.remove(
            file_path
        )

        flash(
            f"{safe_filename} deleted successfully."
        )

    else:

        flash(
            "Workspace file not found."
        )

    return redirect(
        url_for("cloud_workspace")
    )


# ============================================================
# FAVORITES
# ============================================================

@app.route("/favorites", methods=["GET", "POST"])
def favorites():

    if not login_required():
        return redirect(url_for("login"))

    available_tools = {
        "pdf_tools": {
            "name": "PDF & Documents",
            "endpoint": "pdf_tools",
            "icon": "📄"
        },
        "image_tools": {
            "name": "Image Tools",
            "endpoint": "image_tools",
            "icon": "🖼️"
        },
        "text_tools": {
            "name": "Text Tools",
            "endpoint": "text_tools",
            "icon": "📝"
        },
        "developer_tools": {
            "name": "Developer Tools",
            "endpoint": "developer_tools",
            "icon": "💻"
        },
        "ai_agent": {
            "name": "Agentic AI",
            "endpoint": "ai_agent",
            "icon": "🤖"
        },
        "cloud_workspace": {
            "name": "Cloud Workspace",
            "endpoint": "cloud_workspace",
            "icon": "☁️"
        }
    }

    favorite_tools = session.get("favorite_tools", [])

    if request.method == "POST":

        tool_key = request.form.get("tool_key")
        action = request.form.get("action")

        if tool_key in available_tools:

            if action == "add" and tool_key not in favorite_tools:
                favorite_tools.append(tool_key)
                flash("Tool added to Favorites!")

            elif action == "remove" and tool_key in favorite_tools:
                favorite_tools.remove(tool_key)
                flash("Tool removed from Favorites!")

            session["favorite_tools"] = favorite_tools

        return redirect(url_for("favorites"))

    favorite_list = []

    for key in favorite_tools:
        if key in available_tools:
            tool = available_tools[key].copy()
            tool["key"] = key
            tool["url"] = url_for(tool["endpoint"])
            favorite_list.append(tool)

    return render_template(
        "favorites.html",
        name=session["user_name"],
        favorite_tools=favorite_list,
        available_tools=available_tools
    )


# ============================================================
# HISTORY
# ============================================================

def add_history(name, endpoint):
    from datetime import datetime

    history_list = session.get("activity_history", [])

    history_list.insert(0, {
        "name": name,
        "time": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
        "url": url_for(endpoint)
    })

    session["activity_history"] = history_list[:50]
    session.modified = True

@app.route("/settings")
def settings():

    if not login_required():
        return redirect(url_for("login"))

    return render_template(
        "settings.html",
        name=session["user_name"]
    )
    
@app.route("/history")
def history():

    if not login_required():
        return redirect(url_for("login"))

    history_list = session.get("activity_history", [])

    return render_template(
        "history.html",
        name=session["user_name"],
        history_list=history_list
    )


@app.route("/clear-history", methods=["POST"])
def clear_history():

    if not login_required():
        return redirect(url_for("login"))

    session["activity_history"] = []
    session.modified = True

    flash("History cleared successfully!")

    return redirect(url_for("history"))

# ============================================================
# LOGOUT
# ============================================================

@app.route(
    "/logout"
)
def logout():

    session.clear()

    flash(
        "You have been logged out successfully."
    )

    return redirect(
        url_for("login")
    )


# ============================================================
# RUN APPLICATION
# ============================================================

if __name__ == "__main__":

    with app.app_context():

        db.create_all()

    app.run(
        debug=True
    )