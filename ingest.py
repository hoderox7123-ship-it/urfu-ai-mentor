import os

from langchain_community.document_loaders import DirectoryLoader, PyPDFLoader, TextLoader

from langchain_text_splitters import RecursiveCharacterTextSplitter

from langchain_huggingface import HuggingFaceEmbeddings

from langchain_community.vectorstores import FAISS

def build_vector_db():

    documents = []

    txt_loader = DirectoryLoader("data", glob="**/*.txt", loader_cls=TextLoader, loader_kwargs={"encoding": "utf-8"})

    documents.extend(txt_loader.load())

    pdf_loader = DirectoryLoader("data", glob="**/*.pdf", loader_cls=PyPDFLoader)

    documents.extend(pdf_loader.load())

    if not documents:

        return

    for doc in documents:

        src = doc.metadata.get("source", "")

        doc.metadata["source"] = os.path.basename(src)

    text_splitter = RecursiveCharacterTextSplitter(

        chunk_size=800,

        chunk_overlap=150,

        separators=["\n\n", "\n", ".", " ", ""]

    )

    chunks = text_splitter.split_documents(documents)

    embeddings = HuggingFaceEmbeddings(model_name="intfloat/multilingual-e5-base")

    vector_store = FAISS.from_documents(chunks, embeddings)

    vector_store.save_local("faiss_index")

if __name__ == "__main__":

    build_vector_db()
