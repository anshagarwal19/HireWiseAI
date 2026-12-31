import os, re

backend = r'c:\Users\Asus\OneDrive\Desktop\ansh\AGI_HACKS\backend'

files_to_check = [
    'app/main.py',
    'app/services/gemini_analyzer.py', 
    'app/services/extractor.py',
    'app/models/jobs.py',
    'app/models/candidates.py',
    'app/models/evaluations.py',
]

for f in files_to_check:
    fp = os.path.join(backend, f)
    if os.path.exists(fp):
        with open(fp, 'r') as fh:
            content = fh.read()
        # Look for specific patterns
        if '85' in content and '\"' in content:
            print(f'{f}: contains 85')
        if '100' in content and '\"' in content:
            print(f'{f}: contains 100')
        if re.search(r'alice|bob|john', content, re.IGNORECASE):
            print(f'{f}: contains hardcoded name')
        if re.search(r'software engineer|python developer', content, re.IGNORECASE):
            print(f'{f}: contains hardcoded JD text')
        
print("Done checking")