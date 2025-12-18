import requests
from bs4 import BeautifulSoup
import time
import os
import re
import json
import img2pdf

class Doc88Downloader:
    def __init__(self):
        self.session = requests.Session()
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Connection": "keep-alive",
        }
        self.base_url = "https://www.doc88.com"
        self.eb_host = "https://eb1.doc88.com" # This can vary (eb1, eb2, etc.)
        
        # Default cookies from user's request
        default_cookies = "JSESSIONID=A5124A6BB7D00C0355D5C2E6DF27EFA0; cdb_sys_sid=uuivuv4p8ce1lhsvrpivfkqth2; ShowSkinTip_1=1; cdb_uid=120979817; cdb_login_if=1; cdb_logined=1; cdb_change_message=1; cdb_msg_num=0; cdb_RW_ID_2064933037=348; cdb_READED_PC_ID=%2C; showAnnotateTipIf=1; cart_nums=1; Page_Y_40719741300702=-3.0670103092783507; Page_40719741300702=4; cdb_RW_ID_2010391720=148; Page_Y_99320595289105=-136.17525773195877; Page_99320595289105=3; cdb_RW_ID_2091644410=12; Page_Y_99990169244491=297.7979381443299; Page_99990169244491=17; cdb_RW_ID_1976351113=62; Page_Y_63773472053330=-317.74226804123714; Page_63773472053330=12; cdb_RW_ID_1980719598=247; cdb_msg_time=1764747499; cdb_VIEW_DOC_ID=%2C2091644410%2C1976351113%2C1980719598; ZOOM_INDEX=2; Page_Y_17439518495351=19.083619702176403; Page_17439518495351=21; PHPSESSID=uuivuv4p8ce1lhsvrpivfkqth2; doc88_lt=wx; searchType=0; cdb_search_format=PDF"
        self.set_cookies(default_cookies)
        
    def set_cookies(self, cookie_str):
        """Set cookies from a browser cookie string."""
        cookies = {}
        for item in cookie_str.split(';'):
            if '=' in item:
                k, v = item.strip().split('=', 1)
                cookies[k] = v
        self.session.cookies.update(cookies)

    def search(self, keyword, page=1, file_format="PDF"):
        url = f"{self.base_url}/search/post.do"
        params = {
            "from": "1",
            "f": "0",
            "h": "1",
            "t": "1728894524",
            "pageRange": "0",
            "pageNum": "0",
            "format": file_format,
            "p": str(page),
            "q": keyword,
            "sDate": "",
            "eDate": "",
            "ct": "0"
        }
        headers = self.headers.copy()
        headers["X-Requested-With"] = "XMLHttpRequest"
        headers["Referer"] = f"{self.base_url}/tag/{keyword}"
        
        try:
            response = self.session.get(url, params=params, headers=headers, timeout=10)
            if response.status_code != 200:
                print(f"Search failed with status {response.status_code}")
                return []
            
            results = self._parse_search_results(response.text)
            # Double check filtering if API doesn't strictly follow format param
            if file_format:
                results = [r for r in results if file_format.upper() in r['format'].upper()]
            return results
        except Exception as e:
            print(f"Search error: {e}")
            return []

    def _parse_search_results(self, html):
        soup = BeautifulSoup(html, 'html.parser')
        results = []
        items = soup.select('.sd-list-con')
        
        for item in items:
            title_elem = item.select_one('a.sd-title')
            if not title_elem:
                continue
                
            title = title_elem.get('title') or title_elem.get_text(strip=True)
            link = title_elem.get('href')
            doc_id = re.search(r'p-(\d+)\.html', link)
            doc_id = doc_id.group(1) if doc_id else None
            
            info_elem = item.select_one('.sd-intro')
            info_text = info_elem.get_text(strip=True) if info_elem else ""
            
            # Extract pages, format, date from info_text
            pages = re.search(r'页数：(\d+)', info_text)
            pages = int(pages.group(1)) if pages else 0
            
            fmt = re.search(r'格式：(\w+)', info_text)
            fmt = fmt.group(1) if fmt else "Unknown"
            
            results.append({
                "title": title,
                "id": doc_id,
                "link": link if link.startswith('http') else self.base_url + link,
                "pages": pages,
                "format": fmt
            })
            
        return results

    def get_doc_details(self, doc_id):
        url = f"{self.base_url}/p-{doc_id}.html"
        headers = self.headers.copy()
        headers["Referer"] = self.base_url + "/"
        
        try:
            response = self.session.get(url, headers=headers, timeout=10)
            if "网络环境安全验证" in response.text:
                print("检测到验证码，请在浏览器中访问该文档并完成验证。")
                return None
                
            # Extract Config object
            config_match = re.search(r'var\s+Config\s*=\s*({.*?});', response.text, re.DOTALL)
            details = {"title": f"doc_{doc_id}", "id": doc_id, "pages": 0, "eb": "eb1", "v": ""}
            
            if config_match:
                config_str = config_match.group(1)
                # Extract specific fields using regex to avoid JSON parsing issues with JS objects
                pages_match = re.search(r'page_count\s*:\s*(\d+)', config_str)
                if pages_match: details["pages"] = int(pages_match.group(1))
                
                eb_match = re.search(r'eb\s*:\s*[\'"](\w+)[\'"]', config_str)
                if eb_match: details["eb"] = eb_match.group(1)
                
                v_match = re.search(r'v\s*:\s*[\'"]([\d\.]+)[\'"]', config_str)
                if v_match: details["v"] = v_match.group(1)

            # Fallback for title and pages
            soup = BeautifulSoup(response.text, 'html.parser')
            if soup.title:
                details["title"] = soup.title.string.replace("-道客巴巴", "").strip()
            
            if details["pages"] == 0:
                page_match = re.search(r'页数：(\d+)', response.text)
                if page_match: details["pages"] = int(page_match.group(1))
            
            return details
            
        except Exception as e:
            print(f"获取详情失败: {e}")
            return None

    def download_page(self, doc_id, page_num, output_dir, eb="eb1", v=""):
        """Download a single page as an image with retries."""
        url = f"https://{eb}.doc88.com/get_page-{doc_id}-{page_num}.do"
        params = {"v": v} if v else {}
        
        headers = self.headers.copy()
        headers["Referer"] = f"{self.base_url}/p-{doc_id}.html"
        headers["Accept"] = "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
        
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Use verify=False if SSL issues persist, but try with True first
                response = self.session.get(url, params=params, headers=headers, timeout=20)
                if response.status_code == 200:
                    # Check if it's an image or SVG
                    ext = "png"
                    if "svg" in response.headers.get("Content-Type", "").lower():
                        ext = "svg"
                    
                    file_path = os.path.join(output_dir, f"{page_num:03d}.{ext}")
                    with open(file_path, "wb") as f:
                        f.write(response.content)
                    return file_path
                elif response.status_code == 403:
                    print(f"第 {page_num} 页下载被拒绝 (403)，可能需要更新 Cookie。")
                    return None
                else:
                    print(f"第 {page_num} 页下载失败: 状态码 {response.status_code}")
            except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
                if attempt < max_retries - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
                print(f"第 {page_num} 页下载连接异常: {e}")
            except Exception as e:
                print(f"第 {page_num} 页下载发生未知错误: {e}")
                break
        return None

    def merge_to_pdf(self, image_dir, output_pdf):
        """Merge all images in a directory into a single PDF."""
        images = [os.path.join(image_dir, f) for f in os.listdir(image_dir) if f.endswith(('.png', '.jpg', '.jpeg'))]
        images.sort()
        
        if not images:
            print("No images found to merge.")
            return False
            
        try:
            with open(output_pdf, "wb") as f:
                f.write(img2pdf.convert(images))
            print(f"Successfully created PDF: {output_pdf}")
            return True
        except Exception as e:
            print(f"Error merging PDF: {e}")
            return False

if __name__ == "__main__":
    downloader = Doc88Downloader()
    
    # Optional: Set cookies if you have them from your browser to bypass CAPTCHA
    # downloader.set_cookies("your_cookie_string_here")
    
    keyword = input("请输入搜索关键词: ").strip()
    if not keyword:
        print("关键词不能为空")
        exit()

    print(f"正在搜索 '{keyword}' (仅限 PDF)...")
    results = downloader.search(keyword, file_format="PDF")
    
    if not results:
        print("未找到相关 PDF 文档。")
        exit()

    print(f"\n找到以下 {len(results)} 个 PDF 结果:")
    print("-" * 60)
    for i, res in enumerate(results):
        print(f"[{i+1}] {res['title']}")
        print(f"    ID: {res['id']} | 页数: {res['pages']} | 格式: {res['format']}")
    print("-" * 60)

    try:
        choice = input("\n请输入要下载的编号 (多个请用逗号隔开, 直接回车取消): ").strip()
        if not choice:
            print("已取消下载。")
            exit()
            
        indices = [int(x.strip()) - 1 for x in choice.split(',') if x.strip().isdigit()]
        
        for idx in indices:
            if 0 <= idx < len(results):
                target = results[idx]
                doc_id = target['id']
                title = re.sub(r'[\\/:*?"<>|]', '_', target['title']) # Sanitize filename
                
                print(f"\n--- 正在处理: {title} (ID: {doc_id}) ---")
                
                # Create output directory
                output_dir = os.path.join("downloads", doc_id)
                os.makedirs(output_dir, exist_ok=True)
                
                # Get details (might trigger CAPTCHA)
                details = downloader.get_doc_details(doc_id)
                if details:
                    pages = details.get('pages', target['pages'])
                    eb = details.get('eb', 'eb1')
                    v = details.get('v', '')
                    print(f"总页数: {pages} | 资源服务器: {eb} | 版本: {v}")
                    
                    downloaded_files = []
                    for p in range(1, pages + 1):
                        print(f"正在下载第 {p}/{pages} 页...", end="\r")
                        file_path = downloader.download_page(doc_id, p, output_dir, eb=eb, v=v)
                        if file_path:
                            downloaded_files.append(file_path)
                        time.sleep(1.5) # 稍微增加延迟，避免被封
                    
                    print(f"\n已下载 {len(downloaded_files)} 页。")
                    
                    if downloaded_files:
                        pdf_path = f"{title}.pdf"
                        downloader.merge_to_pdf(output_dir, pdf_path)
                else:
                    print(f"无法获取文档 {doc_id} 的详情，可能触发了验证码。")
            else:
                print(f"无效的编号: {idx + 1}")
                
    except ValueError:
        print("输入格式错误。")
    except Exception as e:
        print(f"发生错误: {e}")
