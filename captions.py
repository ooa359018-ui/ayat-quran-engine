# Caption/title builder: python captions.py "اسم السورة" "الآيات" [full]
# Keeps YouTube titles within 100 characters and adds the standard hashtags.
import sys
TAGS = '#قرآن #تلاوة #آيات #عبدالباسط #quran'
name = sys.argv[1]; ref = sys.argv[2]
full = len(sys.argv) > 3 and sys.argv[3] == 'full'
title = f'سورة {name} كاملة - عبدالباسط عبدالصمد' if full else f'سورة {name} {ref} - عبدالباسط عبدالصمد'
if len(title) > 100: title = title[:97] + '...'
print('TITLE:', title)
print('CAPTION:', f'{title}\n{TAGS}')
