import re

def split_into_paras(text:str)->list:
    paras=text.split("\n\n")
    fin=[]

    for p in paras:
        p=p.strip()

        if p:
            fin.append(p)

    return fin

def combine_paragraphs(paragraphs: list, max_chars: int = 1200) -> list:
    
    chunks=[]

    curr=""
    for p in paragraphs:
        if not curr:
            curr=p
            continue 

        temp=curr+"\n\n"+p

        if len(temp)<=max_chars:
            curr=temp
        else:
            chunks.append(curr)
            curr=p

    
    if curr:
        chunks.append(curr)
    return chunks

def split_long_paragraph(paragraph: str, max_chars: int = 1200) -> list:


    if len(paragraph)<=max_chars:
        return [paragraph]

    else:
        sentences = re.split(r'(?<=[.!?])\s+', paragraph)

        fin=[]
        curr=""
        for s in sentences:

            if not curr:
                curr=s

            temp=curr+"\n"+s

            if len(temp)<=max_chars:
                curr=temp
            else:
                fin.append(curr)
                curr=s

        if curr:
            fin.append(curr)
        return fin

def chunk_page(text: str, max_chars: int = 1200) -> list:

    chunked_paras=split_into_paras(text)

    processed_paras=[]
    for x in chunked_paras:
        temp=split_long_paragraph(x,max_chars)
        processed_paras.extend(temp)

    chunked_paras = combine_paragraphs(processed_paras, max_chars)
    return chunked_paras

def add_chunk_metadata(chunks: list,document_id: str,page_number: int) -> list:
    fin=[]
    ind=0
    for c in chunks:
        d={
            "document_id":document_id,
            "chunk_index":ind,
            "page_number":page_number,
            "chunk_id": f"{document_id}_p{page_number}_c{ind}",
            "text":c
        }
        fin.append(d)
        ind+=1

    return fin

def chunk_page_with_metadata(
    text: str,
    document_id: str,
    page_number: int,
    max_chars: int = 1200
) -> list:
    if not text or not text.strip():
        return []

    fin=chunk_page(text,max_chars)
    temp=add_chunk_metadata(fin,document_id,page_number)

    return temp