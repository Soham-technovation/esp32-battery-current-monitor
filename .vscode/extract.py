import cv2
import numpy as np

# Load the provided image
image = cv2.imread('MON_2.jpg')
original = image.copy()
gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

# Apply Gaussian blur
blurred = cv2.GaussianBlur(gray, (5, 5), 0)

# Use standard binary thresholding instead of inverted, 
# because the background is dark and the images are brighter.
thresh = cv2.threshold(blurred, 40, 255, cv2.THRESH_BINARY)[1]

# Find contours of the distinct images
contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

count = 1
for c in contours:
    # Lowered the area threshold significantly to catch the small thumbnails
    if cv2.contourArea(c) > 500: 
        x, y, w, h = cv2.boundingRect(c)
        cropped = original[y:y+h, x:x+w]
        
        # Save each extracted image
        filename = f'separated_pic_{count}.jpg'
        cv2.imwrite(filename, cropped)
        print(f"Saved {filename}")
        count += 1

print(f"Successfully extracted {count-1} images.")