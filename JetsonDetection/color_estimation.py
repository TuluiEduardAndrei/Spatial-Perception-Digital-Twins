import numpy as np
import cv2 as cv

# Returns the average RGB color of the central 15% of the bounding box.
def average_color(image, x1, y1, x2, y2, factor=0.15):
    bbox_center_x = (x1 + x2) / 2
    bbox_center_y = (y1 + y2) / 2

    length = x2 - x1
    bbox_height = y2 - y1

    length_center_box = length * factor
    width_center_box = bbox_height * factor

    cropped_image = image[
        int(bbox_center_y - width_center_box / 2):int(bbox_center_y + width_center_box / 2),
        int(bbox_center_x - length_center_box / 2):int(bbox_center_x + length_center_box / 2)
    ]

    if cropped_image.size == 0:
        return None

    average_value = np.mean(cropped_image, axis=(0, 1))

    return average_value

# Applies K-Means to the inner 85% of the bounding box and returns
# the RGB centroid of the most frequent cluster in the central 15%.
def estimate_dominant_color(image, x1, y1, x2, y2, num_clusters=4, crop_ratio=0.85, center_ratio=0.15):
    bbox_center_x = (x1 + x2) / 2
    bbox_center_y = (y1 + y2) / 2

    bbox_width = x2 - x1
    bbox_height = y2 - y1

    crop_width = bbox_width * crop_ratio
    crop_height = bbox_height * crop_ratio

    cropped_image = image[
        int(bbox_center_y - crop_height / 2):int(bbox_center_y + crop_height / 2),
        int(bbox_center_x - crop_width / 2):int(bbox_center_x + crop_width / 2)
    ]

    # Three RGB channels per pixel
    if cropped_image.size < num_clusters * 3:
        return None

    pixels = cropped_image.reshape((-1, 3))
    pixels = np.float32(pixels)

    termination_criteria = (cv.TERM_CRITERIA_EPS + cv.TERM_CRITERIA_MAX_ITER, 10, 1.0)

    _, labels, centroids = cv.kmeans(
        pixels, num_clusters, None, termination_criteria, 10, cv.KMEANS_RANDOM_CENTERS
    )

    # Restore the spatial arrangement of cluster labels
    labels = labels.reshape(cropped_image.shape[:2])

    crop_center_x = labels.shape[1] / 2
    crop_center_y = labels.shape[0] / 2

    center_width = bbox_width * center_ratio
    center_height = bbox_height * center_ratio

    central_labels = labels[
        int(crop_center_y - center_height / 2):int(crop_center_y + center_height / 2),
        int(crop_center_x - center_width / 2):int(crop_center_x + center_width / 2)
    ]

    if central_labels.size == 0:
        return None

    dominant_label = np.argmax(np.bincount(central_labels.ravel()))

    return centroids[dominant_label]












