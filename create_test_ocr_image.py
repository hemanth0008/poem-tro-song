from PIL import Image, ImageDraw, ImageFont
img = Image.new('RGB',(800,300),'white')
d = ImageDraw.Draw(img)
text = 'Smoke across the river\nwhispers in twilight'
d.text((40,80), text, fill='black')
img.save('test_ocr.png')
print('created:test_ocr.png')