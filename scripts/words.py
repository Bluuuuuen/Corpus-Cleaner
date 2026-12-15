import unicodedata

def count_words(text):
    def start(c):return unicodedata.category(c)[0] in 'LN'
    def inside(c):return unicodedata.category(c)[0] in 'LMN'
    total=0;i=0
    while i<len(text):
        if not start(text[i]):i+=1;continue
        total+=1;i+=1
        while i<len(text) and inside(text[i]):i+=1
        while i+1<len(text) and text[i] in "-'’" and start(text[i+1]):
            i+=2
            while i<len(text) and inside(text[i]):i+=1
        while i+1<len(text) and text[i] in '.,' and unicodedata.category(text[i+1])[0]=='N':
            i+=2
            while i<len(text) and unicodedata.category(text[i])[0]=='N':i+=1
    return total

