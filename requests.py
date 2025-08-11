#--------========--------
#
#	Mock requests using actual system curl binary
#	Because Cloudflare somehow blocks python libs, but native curl works regarldess of headers?
#
#	Erik Johnson, EkriirkE
#	2025-08-10
#
#--------========--------
import os
import subprocess
import time
import datetime
import re
import json as jsonlib

class Session:
	headers={}
	cookie_jar=None
	verbose=0
	cors=False
	auto_retry=False
	etag=None

	class Request:
		url=None

		def __init__(self,url):
			self.url=url

	class Response:
		headers=None
		status_code=None
		reason=None
		content=None
		request=None
		ok=None

		def __init__(self,url=None):
			self.request=Session.Request(url=url)

		def json(self):
			try:return jsonlib.loads(self.content)
			except:return None

	def __init__(self,headers={},cookie_jar=None):
		self.headers=headers
		self.cookie_jar=cookie_jar

	def parse_headers(self,text):
		return {l.split(": ",1)[0]:l.split(": ",1)[1] for l in text.split("\n") if l}

	def load_headers(self,text):
		self.headers=self.parse_headers(text)

	def request(self,method,url,headers=None,cookie_jar=None,data=None,file=None):
		if self.cors and method!="OPTIONS":
			self.options(url,{
				"Access-Control-Request-Method":method,
				"Access-Control-Request-Headers":"content-type",
				**headers},cookie_jar)
		res=self.Response(url=url)
		cmd=f"curl -s -v -X {method} \"{url}\""
		if cookie_jar is None: cookie_jar=self.cookie_jar
		if headers is None: headers=self.headers
		if cookie_jar: cmd+=f" --cookie-jar {cookie_jar} -b {cookie_jar}"
		if headers: cmd+=" "+" ".join([f"-H \"{k}: {v}\"" for k,v in headers.items()])
		if self.cors and self.etag and "If-None-Match" not in headers:
			cmd+=f" -H \"If-None-Match: {self.etag}\""
		if data:
			cmd+=f" --data-binary @-"
			if self.verbose>2: print(f"{data=}")
		else:data=""
		if not isinstance(data,bytes): data=data.encode()
		if file: cmd+=f" -o \"{file}\""
		if self.verbose>3: print(cmd)
		for retry in range(3):
			res.status_code=0
			res.headers={}
			r=subprocess.Popen(cmd,shell=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,stdin=subprocess.PIPE).communicate(input=data)
			res.content=r[0]
			for l in r[1].decode().split("\n"):
				if not (l:=l.strip()): continue
				if l[0]=="<":
					if self.verbose: print(l)
					if rr:=re.match(r"^< HTTP/([\d.]+) (\d+) ?(.*)$",l):
						res.status_code=int(rr.group(2))
						res.reason=rr.group(3)
						continue
					s=l[2:].split(": ",1)
					if len(s)==2: res.headers[s[0]]=s[1]
				elif l[0]==">" and self.verbose>1: print(l)
				elif self.verbose>3: print(l)
			if self.verbose>2: print(r[0])
			if res.status_code==429 and self.auto_retry:
				t=int(res.headers["retry-after"])
				print(f"Throttled! Retry: {datetime.timedelta(seconds=t)}")
				time.sleep(t+2)
			break
		self.etag=res.headers.get("etag")
		res.ok=res.status_code<400
		if file:
			try:dt=time.mktime(time.strptime(res.headers.get("last-modified"),"%a, %d %b %Y %H:%M:%S %Z"))
			except:
				try:dt=time.mktime(time.strptime(res.headers.get("date"),"%a, %d %b %Y %H:%M:%S %Z"))
				except:dt=None
			if dt: os.utime(file,(dt,dt))
		return res
	
	def options(self,url,headers=None,cookie_jar=None):
		return self.request("OPTIONS",url,headers or {k:v for k,v in self.headers.items() if k.lower() not in ("content-type")},cookie_jar)
	
	def get(self,url,headers=None,cookie_jar=None,file=None):
		return self.request("GET",url,headers,cookie_jar,None,file)
	
	def post(self,url,headers=None,cookie_jar=None,data=None,json=None,file=None):
		if json: data=jsonlib.dumps(json,separators=(',',':'))
		return self.request("POST",url,headers,cookie_jar,data,file)
