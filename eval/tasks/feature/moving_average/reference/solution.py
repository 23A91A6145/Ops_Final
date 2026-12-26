def moving_average(values, width):
    if width < 1:
        raise ValueError('width must be positive')
    return [round(sum(values[i:i + width]) / width, 4) for i in range(len(values) - width + 1)]
