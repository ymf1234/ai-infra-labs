"""第 33 季的教学报价函数。单位为整数元。"""
def price(adults, students, free):
    if not all(type(x) is int and x>=0 for x in (adults, students, free)):
        raise ValueError('人数应为非负整数')
    paid=adults+students
    face=30*adults+15*students
    discount=3*paid if paid>=10 else 0
    return ('G' if paid>=10 else 'S',paid,face,discount,face-discount)

