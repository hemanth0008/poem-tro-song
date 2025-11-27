from PIL import Image, ImageDraw, ImageFont
img = Image.new('RGB',(800,300),'white')
d = ImageDraw.Draw(img)
text = 'Smoke across the river
whispers in twilight'
try:
    # Try to load a default font
    font = ImageFont.truetype("arial.ttf", 20)
except IOError:
    # If arial is not found, use the default bitmap font
    font = ImageFont.load_default()
d.text((40,80), text, fill='black', font=font)
img.save('test_ocr.png')
print('created:test_ocr.png')
