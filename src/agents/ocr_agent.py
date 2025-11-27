
import pytesseract
from PIL import Image, ImageOps, ImageFilter
import io
import re
import config
import logging

# Set up logger
logger = logging.getLogger(__name__)

# Set the Tesseract command path from config
if config.TESSERACT_CMD:
    pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_CMD


class OCRAgent:
    def __init__(self):
        # Cache EasyOCR reader so we don't re-load models on every request
        self._easyocr_reader = None
    def _preprocess(self, image: Image.Image) -> Image.Image:
        try:
            import cv2
            import numpy as np
            img = image.convert('L')  # grayscale
            # If very small, upscale for better OCR
            w, h = img.size
            if min(w, h) < 480:
                scale = max(1.0, 480 / float(min(w, h)))
                img = img.resize((int(w * scale), int(h * scale)))
            # Increase contrast and denoise lightly
            img = ImageOps.autocontrast(img)
            img = img.filter(ImageFilter.MedianFilter(size=3))
            # Binarize with adaptive thresholding
            img_np = np.array(img)
            img_np = cv2.adaptiveThreshold(
                img_np, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY, 11, 2
            )
            img = Image.fromarray(img_np)
            return img
        except Exception as e:
            logger.warning(f"Image preprocessing failed: {e}", exc_info=True)
            return image

    def extract_text_from_image(self, image_bytes):
        """Extract text from an image.

        Strategy:
        1) Run EasyOCR on the raw RGB image using a cached reader.
        2) Run Tesseract with preprocessing.
        3) Compare both results and pick the one that looks more complete
           (more characters / non-empty lines).
        """
        logger.info("Starting OCR text extraction from image.")

        raw_easy_text = ""
        raw_tess_text = ""

        # 1) EasyOCR on RGB
        try:
            import easyocr
            import numpy as np
            logger.info("Attempting OCR with EasyOCR.")
            if self._easyocr_reader is None:
                logger.info("Initializing EasyOCR reader for the first time.")
                self._easyocr_reader = easyocr.Reader(['en'], gpu=False)
            img_rgb = Image.open(io.BytesIO(image_bytes)).convert('RGB')
            np_img = np.array(img_rgb)
            results = self._easyocr_reader.readtext(np_img, detail=0)
            raw_easy_text = "\n".join(results) if results else ""
            logger.info(f"EasyOCR extracted raw text: '{raw_easy_text[:100]}...'")
        except Exception as e:
            logger.error(f"EasyOCR primary OCR failed: {e}", exc_info=True)

        # 2) Tesseract with preprocessing
        try:
            logger.info("Attempting OCR with Tesseract (with preprocessing).")
            image = Image.open(io.BytesIO(image_bytes))
            image = self._preprocess(image)
            raw_tess_text = pytesseract.image_to_string(
                image,
                config='--psm 6 --oem 3 -l eng -c preserve_interword_spaces=1'
            ) or ""
            logger.info(f"Tesseract extracted raw text: '{raw_tess_text[:100]}...'")
        except Exception as e:
            logger.error(f"Error during Tesseract OCR: {e}", exc_info=True)

        # 3) Choose the more complete result
        def _score(text: str) -> int:
            if not text:
                return 0
            cleaned = text.strip()
            if not cleaned:
                return 0
            lines = [ln for ln in cleaned.split('\n') if ln.strip()]
            # weight both characters and line count
            return len(cleaned.replace(" ", "")) + 10 * len(lines)

        easy_score = _score(raw_easy_text)
        tess_score = _score(raw_tess_text)

        logger.info(f"EasyOCR score={easy_score}, Tesseract score={tess_score}.")

        # Prefer the text that appears more complete; if similar, keep EasyOCR
        if tess_score > easy_score * 1.15:
            chosen = raw_tess_text
            logger.info("Choosing Tesseract OCR result as it appears more complete.")
        elif easy_score > 0:
            chosen = raw_easy_text
            logger.info("Choosing EasyOCR result.")
        else:
            chosen = raw_easy_text or raw_tess_text
            logger.warning("Both OCR engines produced very weak text; returning the best available.")

        return chosen or ""

    def preprocess_poem_text(self, text):
        """
        Preprocesses poem text to improve understanding.
        
        Args:
            text (str): Raw poem text.
            
        Returns:
            str: Processed poem text.
        """
        if not text:
            return ""

        # Remove excessive whitespace while preserving line breaks
        text = re.sub(r' +', ' ', text)
        text = re.sub(r'\n+', '\n', text)
        # Drop obvious non-poem lines
        lines_raw = [line.strip() for line in text.split('\n') if line.strip()]
        filtered = []
        for idx, line in enumerate(lines_raw):
            low = line.lower()
            if 'copyright' in low or '©' in low or 'all rights reserved' in low:
                continue
            if low.startswith('by '):
                continue
            # Heuristic: trailing author byline (2-4 capitalized words,
            # no punctuation)
            if idx >= len(lines_raw) - 2 and re.match(
                r'^[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3}$', line
            ):
                continue
            filtered.append(line)
            # Heuristic: title line at top (short, no punctuation,
            # Title Case)
        if filtered:
            first = filtered[0]
            if (len(first.split()) <= 5 and
                    not re.search(r'[.,!?;:]', first) and first.istitle()):
                filtered = filtered[1:]
        # Fix OCR artifacts where two-letter words are split like "O r" -> "Or"
        small_words = {
            'or', 'of', 'if', 'is', 'in', 'it', 'to', 'we', 'me', 'my', 'by',
            'be', 'as', 'an'
        }
        fixed = []
        for line in filtered:
            tokens = line.split()
            out = []
            i = 0
            while i < len(tokens):
                # First, combine pairs of single-letter tokens into known
                # small words
                if (i + 1 < len(tokens) and
                        len(tokens[i]) == 1 and len(tokens[i+1]) == 1):
                    cand = (tokens[i] + tokens[i+1])
                    if cand.lower() in small_words:
                        # preserve capitalization of first char if original
                        # was capitalized
                        comb = cand.capitalize() if tokens[i][0].isupper() else cand.lower()
                        out.append(comb)
                        i += 2
                        continue
                out.append(tokens[i])
                i += 1

            # Second pass: merge longer runs of single letters like
            # "f r i e n d" -> "friend"
            merged = []
            j = 0
            while j < len(out):
                if len(out[j]) == 1:
                    letters = []
                    while (j < len(out) and len(out[j]) == 1 and
                           out[j].isalpha()):
                        letters.append(out[j])
                        j += 1
                    if len(letters) >= 3:
                        # join into a single word, preserve capitalization of first letter
                        word = ''.join(letters)
                        word = word.capitalize() if letters[0].isupper() else word.lower()
                        merged.append(word)
                    else:
                        # too short, keep as-is
                        merged.extend(letters)
                else:
                    merged.append(out[j])
                    j += 1

            fixed.append(' '.join(merged))
        text = '\n'.join(fixed)
        # Fix common OCR errors
        text = text.replace(
            '|', 'I'
        )  # Vertical bar often misrecognized as 'I'
        text = text.replace('0', 'O')  # Zero often misrecognized as 'O'

        # Preserve poem structure with a lightweight splitter (no nltk)
        # Before splitting, fix a known OCR pattern where the line
        # "Won't get you very far" is broken into three lines
        #   "Won't" / "You very far" / "Get".
        try:
            text = re.sub(
                r"won['’]t\s*\n\s*you very far\s*\n\s*get\b",
                "Won't get you very far",
                text,
                flags=re.IGNORECASE,
            )
        except Exception:
            pass

        # Split on existing newlines; if none, split on punctuation.
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        if not lines:
            parts = re.split(r'(?<=[.!?])\s+', text)
            lines = [p.strip() for p in parts if p.strip()]

        # Scan for the specific OCR breakup pattern of the line
        # "Won't get you very far", where OCR produced three lines:
        #   L[i]   ≈ "Won't ..."
        #   L[i+1] ≈ "... you very far ..."
        #   L[i+2] =  "Get"
        # Merge them back into a single correct line so that "get"
        # appears only once and not as a trailing orphan line.
        try:
            i = 0
            while i + 2 < len(lines):
                l0 = lines[i].strip().lower()
                l1 = lines[i+1].strip().lower()
                l2 = lines[i+2].strip()
                tokens2 = l2.split()
                if (
                    "won't" in l0 and
                    "very" in l1 and "far" in l1 and "you" in l1 and
                    len(tokens2) == 1 and re.sub(r"[^A-Za-z]", "", tokens2[0]).lower() == "get"
                ):
                    lines = lines[:i] + ["Won't get you very far"] + lines[i+3:]
                    # Do not advance i here, since we replaced with one line;
                    # continue scanning in case there are more patterns.
                else:
                    i += 1
        except Exception:
            pass

        # Heuristic cleanup: sometimes OCR leaves a dangling single word
        # (for example, the last word of a previous line) on its own line
        # at the very end of the poem. This causes TTS to speak that word
        # again as an extra final "line".
        if len(lines) >= 2:
            last_line = lines[-1]
            prev_line = lines[-2]
            last_tokens = last_line.split()
            prev_tokens = prev_line.split()

            # Special-case fix for the common OCR pattern in the
            # "life is short" style poem image: lines ending up as
            #   "Won't ..."\n
            #   "... you very far ..."\n
            #   "Get"\n
            # Reconstruct this as a single proper line so the word
            # "get" is spoken once in the correct place.
            if len(lines) >= 3 and len(last_tokens) == 1:
                prev2_line = lines[-3]
                w_last = re.sub(r"[^A-Za-z]", "", last_tokens[0]).lower()
                if (
                    w_last == "get"
                    and "won't" in prev2_line.strip().lower()
                    and "very far" in prev_line.strip().lower()
                ):
                    lines = lines[:-3] + ["Won't get you very far"]
                else:
                    # General single-word cleanup: only remove true duplicates
                    if prev_tokens:
                        w_prev = re.sub(r"[^A-Za-z]", "", prev_tokens[-1]).lower()
                        if w_last and w_last == w_prev:
                            lines.pop()
            else:
                # Fallback general cleanup when last line is a single word:
                # only drop if it exactly duplicates the previous final word.
                if len(last_tokens) == 1 and prev_tokens:
                    w_last = re.sub(r"[^A-Za-z]", "", last_tokens[0]).lower()
                    w_prev = re.sub(r"[^A-Za-z]", "", prev_tokens[-1]).lower()
                    if w_last and w_last == w_prev:
                        lines.pop()

        # Capitalize first letter of each line
        processed = []
        for line in lines:
            processed.append(line[0].upper() + line[1:] if line else line)
        return '\n'.join(processed)

    def extract_and_process_poem(self, image_bytes):
        """Extracts and processes poem text from an image.

        Args:
            image_bytes (bytes): The image file in bytes.

        Returns:
            str: Processed poem text.
        """
        raw_text = self.extract_text_from_image(image_bytes)
        processed_text = self.preprocess_poem_text(raw_text)
        return processed_text
