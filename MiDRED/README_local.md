# MiDRED（下载于 2026-12-03）
来源：https://huggingface.co/datasets/shangdatalab-ucsd/midred （CC BY 4.0），论文 BioNLP 2024 hogan-etal-2024-midred。
encrypted_*.json 是原文件；decrypted_*.json 由 filekey.key 解密得到（Fernet，先验 HMAC 再用 openssl 解 AES，结果和 decrypt.py 相同）。
每行一个句子：pmid、tokens、entities [start, end, type, id]、relations [h_start, h_end, t_start, t_end, label]。
