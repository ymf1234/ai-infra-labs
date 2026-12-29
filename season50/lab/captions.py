"""WebVTT from the active card. Extracted from the Season 45 media pipeline."""
def subtitles(data):
    lines=[data['title']+' · '+data['distance'],data['date']+' '+data['time']+' 开跑',
           data['place']+' 集合']
    return 'WEBVTT\n\n'+'\n\n'.join(
        f'00:00:{i*4:02}.500 --> 00:00:{i*4+3:02}.500\n{s}' for i,s in enumerate(lines))+'\n'

