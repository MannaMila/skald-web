from PIL import ImageDraw


def unlicensed_wall(image, layout, assets, ground):
    safe = image.copy()
    draw = ImageDraw.Draw(safe)
    for cluster in layout:
        for picture in cluster['pics']:
            if assets[picture['id']].get('licensed_documentation'):
                draw.rectangle((picture['cell_x'] - 3, picture['cell_y'] - 3,
                                picture['cell_x'] + picture['cell_w'] + 3,
                                picture['cell_y'] + picture['cell_h'] + 3), fill=ground)
    return safe
