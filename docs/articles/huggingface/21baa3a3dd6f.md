---
vendor: huggingface
title: Hub 上的后量子 SSH
original_title: Post-quantum SSH on the Hub
url: https://huggingface.co/blog/ssh-post-quantum
date: 2026-12-08
lang: zh
captured: 2026-12-25
extractor: readability-v1
translator: agent
status: translated
body_sha: 79c98f0414e5
---

# Hub 上的后量子 SSH

> **2026 年 12 月 9 日更新：** OpenSSH 版本低于 10.6 时，不要把 `ssh-mldsa44-ed25519` 类型的行加入 `known_hosts`，否则 `ssh-keygen -R` 与 `ssh-keygen -H` 会拒绝整个文件，影响所有主机。官方已更新[下方命令](https://huggingface.co/blog/ssh-post-quantum#on-your-machine)，在旧客户端跳过这些行。如果已经添加，请从 `known_hosts` 文件中移除。感谢报告问题的读者！

**2026 年 12 月 9 日（周三）09:00 UTC**，我们会轮换 `hf.co`（Git over SSH）、`ssh.hf.space`（Spaces）与 `ssh.hf.jobs`（Jobs）的 SSH 主机密钥。每一套新密钥里都包含一把后量子主机密钥。你也可以选择在自己的账户上使用后量子 SSH 密钥。

## 受影响的用户

如果你通过 SSH 连接 Hub——无论是在自己的机器上，还是在 CI 里——就会受到影响：

- 用 Git：在你的仓库里运行 `git remote -v`。如果 remote 以 `git@hf.co:` 开头，请继续往下读。如果它以 `https://huggingface.co/` 开头，那对你没有任何变化；
- 连接某个 Space 或某个 Job，用的是 `ssh`，或者 `hf spaces ssh` 与 `hf jobs ssh`。

token 与 HTTPS 访问不受影响。

## 有哪些变化

2026 年 12 月 9 日 09:00 UTC：

- `hf.co`、`ssh.hf.space` 与 `ssh.hf.jobs` 的主机密钥会发生变化；
- `hf.co`、`ssh.hf.space` 与 `ssh.hf.jobs` 会拒绝使用 SHA-1 的 RSA 签名（`ssh-rsa`）。

任何长度的 RSA 密钥都继续可用：自 7.2（2016 年）以来的每一个 OpenSSH 客户端，都会用 SHA-2（`rsa-sha2-256` 或 `rsa-sha2-512`）为它们签名。只有更老的客户端，或者那些始终用 SHA-1 签名的库，才会受影响。

在三个端点上：

- 服务器提供混合后量子密钥交换 `mlkem768x25519-sha256`。这项能力从 2026 年 12 月 3 日起就已生效。
- 从 2026 年 12 月 7 日起，你可以在 [SSH key settings](https://huggingface.co/settings/keys) 中添加 `ssh-mldsa44-ed25519` 密钥。
- DSA（`ssh-dss`）密钥不再被接受。

你的 Ed25519、ECDSA 与 RSA 密钥都继续可用。

## 你需要做什么

### 在你自己的机器上

轮换之后，你下一次通过 SSH 执行 `git pull` 或 `git push`，或者下一次用 SSH 连接某个 Space 或某个 Job，就会在这里停住：

```
WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!
```

请先安装官方密钥，然后再用严格校验的方式连接：

```
# Remove the old entries from ~/.ssh/known_hosts
ssh-keygen -R hf.co
ssh-keygen -R ssh.hf.space
ssh-keygen -R ssh.hf.jobs

# Add the new entries, copied from the "known_hosts lines" section below.
# Clients older than OpenSSH 10.6 do not know ssh-mldsa44-ed25519: skip those lines.
if ssh -Q key | grep -qx ssh-mldsa44-ed25519; then
  cat >> ~/.ssh/known_hosts
else
  grep -v ssh-mldsa44-ed25519 >> ~/.ssh/known_hosts
fi <<'EOF'
<paste the lines here>
EOF

# Connect: SSH refuses any key that is not in known_hosts
ssh -o StrictHostKeyChecking=yes -T git@hf.co
```

如果你用的是另一个 `known_hosts` 文件，请给 `ssh-keygen -R` 加上 `-f <file>`。如果你是通过 `~/.ssh/config` 里的别名、或者通过自定义端口连接的，请使用你 `known_hosts` 文件里记录的那个名字。

如果你更愿意在 SSH 询问时直接接受密钥，那就把密钥类型和完整的 SHA256 指纹，与[下面的列表](https://huggingface.co/blog/ssh-post-quantum#new-host-key-fingerprints)核对一遍。只要有任何一处对不上，就停下来，并通过 [security@huggingface.co](mailto:security@huggingface.co) 联系我们。

### 在 CI 与自动化里

如果你在 CI、某个 Docker 镜像或者某个部署脚本里固定了我们的主机密钥：

- 在轮换**之前**，把[新的 `known_hosts` 行](https://huggingface.co/blog/ssh-post-quantum#known_hosts-lines)加到旧行旁边。SSH 只要匹配到任意一行就会接受该密钥，所以你的作业能顺利穿过切换过程。
- 在轮换**之后**，把旧行删掉。要注意，`ssh-keygen -R <host>` 会删掉该主机的*所有*行，包括新的那些：请直接编辑文件，或者跑完之后再把新行加回去。

切换过程会持续几分钟。在这期间，一条连接仍有可能落到还在使用旧密钥的服务器上。只要你的文件里两套密钥都在，哪种情况都能连上。

请在 CI 里保留 `StrictHostKeyChecking=yes`，并确认这些固定项写进了你的 Git 进程实际读取的 `known_hosts` 文件。不要用 `ssh-keyscan` 去填它：它的输出未经认证。

我们的服务器不支持 OpenSSH 的 `UpdateHostKeys` 扩展，所以客户端不会自己把新密钥收进来。

### 如果你还在用 DSA 密钥

请把它换成 Ed25519 密钥（`ssh-keygen -t ed25519`），再[把它添加到你的账户](https://huggingface.co/settings/keys)。

## 新的主机密钥指纹

从 2026 年 12 月 9 日 09:00 UTC 起，我们的服务器会出示下面这些密钥。

`hf.co`：

```
ED25519           SHA256:dbt2eFXulrxTk9MqjCF0R7u389eHU31jtukZ0H0S9XA
ECDSA             SHA256:OLPPfgCLE0YHfCAibysvBRBrrHuY41Rn5ioaaYxpu2Q
RSA               SHA256:Lr8HviRpbPoK+9BBl617fr3g8ZwBAEqgyFvVM3IxzkM
MLDSA44-ED25519   SHA256:aFj2Bc9LTzUCvve365QR4mhIuEwJ+hN0SFirsgvPPAw
```

`ssh.hf.space`：

```
ED25519           SHA256:smPx/JsoCaURTEX2lTcqkQhj53UUhglLtd5x7vBsdMI
MLDSA44-ED25519   SHA256:ayeTzFcpS8uCRxx5+udanLxMf7Hv3WgH1MdJeKdgfAc
```

`ssh.hf.jobs`：

```
ED25519           SHA256:63p4RKJiW4Xb3ztGI2SwdcErn8TeZWHcsMikmQwPq1k
MLDSA44-ED25519   SHA256:2XcMcCpwufVp38Xh8J9IuH6RO1vc7gCjF4orqpvyTLc
```

在此之前，它们出示的还是当前这些密钥：

```
hf.co          ED25519           SHA256:dVjzGIdV7d6cwKIeZiCoRMa2gMvSKfGZAvHf4gMiMao
hf.co          ECDSA             SHA256:aBG5R7IomF4BSsx/h6tNAUVLhEkkaNGB8Sluyh/Q/qY
hf.co          RSA               SHA256:uqjYymysBGCXXiMVebB8L8RIuWbPSKGBxQQNhcT5a3Q
hf.co          MLDSA44-ED25519   SHA256:IL0b936CC6dYQ6cNwcdrLtIz0p0keo2oo/1MsZDKswk
ssh.hf.space   ED25519           SHA256:hDOLEkms3mtv/Nkk1Nanj2qb1aHuOJWWE1nv1DfIZ5I
ssh.hf.space   MLDSA44-ED25519   SHA256:aadkIxUh1Y8ZgfAswl9fM9eQGM6ghDEiggnXedFbjmA
ssh.hf.jobs    ED25519           SHA256:+b69EmerC8mh2apqi2A5fJMuyoIDhfIMUFiRpigZSyg
ssh.hf.jobs    MLDSA44-ED25519   SHA256:u1huMl/45OkgT7OX6TjdhcWgKT387k47hl7KyXc7MNA
```

要检查你 `known_hosts` 文件里那些条目的指纹：

```
ssh-keygen -l -F hf.co
```

### known_hosts 行

```
hf.co ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGNYgm/8BnQtYUvEuKYVv0k7zbhdJO7P+EdZMOlMqVVb
hf.co ecdsa-sha2-nistp256 AAAAE2VjZHNhLXNoYTItbmlzdHAyNTYAAAAIbmlzdHAyNTYAAABBBIOTmDkOLWHOIH2nB1qUxbTJPl2doeJggbpF5XKz3G+5XYXC+5iMKAnJDPTaqNZnVq7ErjssZPhl16Xbv4B/QMw=
hf.co ssh-rsa AAAAB3NzaC1yc2EAAAADAQABAAABgQDPuuzMyquz4wVXYbgJeWfiwM/wxksF0fjvcm1iFPBZLMuHXkOFScEz7OYdXxWYu8k3Pe33xJdxLlm6u4ZrqGB5VoW3M8o97fsnTpEiRKpRIafvA7vDRgi4xy/67pUcFJKopm3MgNOLKbIzEW8F+swls/AhK4PYlVhvSRa7F/ZaqioVfgcWdV4+roMP86ldG6TNx8t2Z3KbeQfCIc8Nn1x7o3nLsa0wppNTTcdRQ9dBBufOWyQ1VqoZTu1iRD5FZBy/G0+HmTqBJbAKsTwJagCloBdP4glf8lnRdQBWTK30HD1O2V52WCtSqlBiA6xtlc7somP7ytnYapyh6z7wvM5QBC/7PMnnv5Bm4ENKXjPNOKitSjhj1v4I121Kd2jt2KFgHx/Tm80TJKZrut6VUlFhEJlFdj1cv89Tqr8zAgEnpPI9Q7I8S+q+uvG6sD6yxZ1RJW0wrngE0/xVYys7VtYhqwLUwdsO458OvIkNTjmyF7zQ4RXSWw6vN/aXGiGVNX8=
hf.co ssh-mldsa44-ed25519 AAAAE3NzaC1tbGRzYTQ0LWVkMjU1MTkAAAVA2xOEEJMkk3/0wcFK3gTd3iooLR0i7zDam1mFGOnf+s9/SN92OJHEpaEdYG5htXhZrI6A9eogJKDjd/7VmASuSPhZaDSdr+doXHn3/26STRgzn71AFtRfWNhZdlhfFuH+8ZXgpjG4WJro2NHmDZGIXG03IFT+NPVLUJcEiCsgp+wBOf2IifSMZ9LhtSAdYHhIfb3vGfUcjh8fvJrB1I3rojW/N+yYKitwd3rvn5EpkzXK2ANPb4QO99kBRnwR6+W9WGEYWxyhyorGq3BIs4OO1q1fR0hhOaSPlDaluI+wADhBZiHx15R2Pc52Tkvwa5ViXn4Q2hZJmdr6l42JRNE3YC3Ww7rGzyjfBzMddBNNha0KvOIb9lnN3KLDwJWDMAklP8BA8yU9o97VuLJusCm6KknGx9LgHvD0C6yUCMb+IfJLbvvVnLn1ZE96M01gfk85x1FRlc/C97wWK/yx/cKxBaehvKVz93o02nlG5/IXd3FY8xcOtX6eJm/OQEA0VidJZ29eVOdEWuLqcS8oo083PdRCh9QfPwat68qLaA+lVxKu2ycr5GzLXaHgvN+/WUVhwhbXQlSHHl2oAEJcX/FCsGmeyr0Cj8XoNK1wu64mFFPPsbUQXJ3Ave1EJUu/PXXHdosOF/XVVgeIzgxnERYP6CNt/BAfc94+aDPRb6CnpWghUfndmR3gxPiYgeVfVGTlYctyhd1dRRaEMMEEx6O+LxjERat8k2VbU+Msm6W5jvwBVUbXkqiygXMMiEb0myzKxi+8so+Dfg7RYIJPksT6BCtA7ySUPU27ujs2UYNnJxNHaHFwBfgn2C+mmZNGRjVm58hxbZdx/zYiwCq+a6fxx2Emx+nTyC8BPZlcn2GAj9mYfrECdXykqSxVp1hgp4vP49shLCi5kuFmI69TmamTIZaBfl54+7qAzy+udl3y+f7X+rYv8IWjX/HE3V4rnsvDH/gf5oYW6Tu/g8Qspv6OIGvAyh2NM6LZaY7bEyBC6TUu0PqUCC9mrB6qry6ukIMKW4S4Tf5FJQiAmnhb82h22q4mgW7pKL2q2jscWFcQQeE4ZMnde1LOLmqrjvSmvfJovmXL9DLe1717ORZIE1E6Wf5Jf6XdUPscDGIKi/CCW5CoAU2AMRmxsqrF4YJK4Rr9N2UYBqloD03alH0JosfkfvQY4teHxEoboCftW56bf0wkjRdEEePHa0qxKRukzkoLX/z6qTPXkMf+fuNspbMezrY4hFJpw/j0YBmBIkTqnWeAfhA/vVxNbgzBTHTcVOodNCEzMfRjqyS0oDeUImVpHhxIrHNV46mWIJEKN98ptL+t2ayXysvyFXJTAUckaPdNbdwuCwpozeWSIJvXYrpxRQY492gqfye6bhClH8DxJHAOHSekYSzWoYMPbKIwUUV1pqQMxNnDK/YrlToA4rfJyaWDmYh7S6eNj/WOFHXnE1r4brITkEvbmu4lMvnH0mu2KFMFn0w+FsHfeSJLe8OBp+er/cYBK2ypO/Qx4oi6tyYmP1e+htFmnKCg/k4hZZDl7CYyUacIkgNkIvj99PzMvQo0ZssicQu+qE/yCuGeP2y/6FkbUkCBh6uQs3Q2JMosZyFbpqMrrkjnxRRQRS1k3oJ2L7RcKfHscpMhp9ySeGuavGE5PpCjbboeWwKFmxsQzRhXBM1RM5LDvHUhqFLFR+9eb1zgmZAifWRnHisq72SQRMGacMmurq+kDxb519EdYpLNSg/3eMw9xwzkMxb40QTCSoehhuJ3QoJSTsnuv3efLQC6CNDxNUGXMQnaKCBH
ssh.hf.space ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIGwmvPbK2/kpwJIkTklkPRVbyNVLYQ9xaWkzft8Ev2/F
ssh.hf.space ssh-mldsa44-ed25519 AAAAE3NzaC1tbGRzYTQ0LWVkMjU1MTkAAAVAFYfm8ne/BEMWOVWONvAFyXhkz0YQwVAHQLhssjY7719+uonuofO2bnnsED6O/F/45c0b5UmLcRpKL/5Vh6aLnfXlZz3hdkRnSrEqqzqn/RP/GK+r5FC3DHuK8Yln2bmYpfmLL1TjtrF1kkvO+Zr3opNUMO+tjvPbkuZVQDlJVrYTZb5I7Ctg5RzEMK69et8BJmf/p5Fo5IPJohoqmzjVpq1EtnR9X9fR2ZzdODphNS255Ioat1sSdLiTOw0SVzAbIEPduHCJhmHCgBBdU9Oh9I6qIOUFOJuRf7h4CLCRor3kK+a+NzsD1XpZ3m71G7Mtjh8XmDVGiUnQNTHNkZ25D0WiUk5i8ca/Hgo36VUcSMyXy/9bcumeQjmuyX8/1fgwOCqrd0SYOc3JBPDDvUSWScQA/Bh+tb0NJ6isPQf/MBJyIK6JBfGr64lIhlRFoYQ0qpZ+n1IuYaMkCOY7u1CaUmr/6BR38n9aQiENSWoS9B5JTuHHAQ7tDFN8+n3d1N+MwS8OaHbbSuSTEi19f6ktpea+DNj3gvmSIpMMyFfx+VPxOBJrxZKtwQamUV+6HaV5s0uoUPkcI4jJ/Qwhf5XfHIRNFtsVs5XJnHeKE/VSHjA1sLorvbKB0gaK0bduccagRgsEGbMuwOF+AP4wmaZMpb8dqOlBlVYGYgYlr/RzQitJfa2BQmLKiO8A/1djsrq+p09/sVHJzICw0pTPekzPvo2L4Lu54UlhjZ02nXUIeFZfzQ3GdcTD0GgrLcTMztYWuEju1/hX5xrYuUMIjiJnYe2Zwf8Nnr0OhvzdrS5pfpJ8rnEutG1/DwrLc46cb8dgNXVfi7K9sTP0+Z7mO6L6gcFSeMF66Ume/9WAie2zM54m+k1L/vRzo1jJ+8DwreBrAoS8bELZkZM3fznVQ5u9jTLvdtK3eROmlCG2Z0SffyubEoPxzqG7xq+0zoYq4Wg6f5EC7qKPn9fqnY7THZc5Ch4lpjdZAkzWV20yMdWXnkHY5zCDR2rDJLndV3TkM3xM/yofg1MnBjLM+owjR5AcxpuTtoZERTQVQVKpK9bw3cE1z9E/VKJcOQqRahCuJZ3qqMP9UepFpHnOmfBqLi2/YMKQ0mxZADR0bvP6KtbV01/XSDEDlM+cXmfH3/Mco5OoyB7LVFmAdEtPmOFdRK9O2au1BS4canSqUXySHMCX16DI76BDt4J8hMXgWIvd98zEjGdnhzKVDc1H67VYgUeLI8rzJh87uUnv3gyGEDhcEoBjRf4Ps+G44M5EMusEAlA6v3c5a9gLNzcfaugWBB/g6WRwD/TV9xst8As5mOWn+/mcgflNARTVN+Q+439apdy3wuzWvcQPiv1jtWfYKOTAcNgVkYdP0Q/nsmS+ANHMCsXUFZaD48aYMjx8neiq+X2TiDoUMuy40PBbdHvhBX3dhjwPiaUcGboT33c+/LUrYZTNILPF06aXUdqNP5jBNnWx6ozNO/KWriUQHrlUAjsj1pfcIJUbIr/ZbYctewxx4e0+BEnv2rvO66IZ0b+eI+51BT3VDiOwuBioUl601Aq+dFaMxmhDesZ9XOZDT0BgXMSHlcJ9nCrBgOXXTlDsf1Nrf+kLUHiov5IvZI8MjIk51xZZwwDs+aA5Cl54WfVNMC1aUZnA8zcI76OFFMfuS1F6r/G+DtpYW33Zi8gf6DXHPPt+yiD9cRJqUgYJ5deeNXEaY1k4frujfB2rOPHmvHnx8YcgiHfGpb5C7mg5ENNoj9LZrfcq4c1IU3OnHoAxZCHCsqy6cTysmy2JY5apx/pU
ssh.hf.jobs ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDEjB+RXNBeumnwUxWByi8U+MpVKC0CoYPkDhO8HxDZB
ssh.hf.jobs ssh-mldsa44-ed25519 AAAAE3NzaC1tbGRzYTQ0LWVkMjU1MTkAAAVAXZD9Pc3wUos1HIi6v2gKXtnd1Sq24r4qt67YEin0qn8A9lpVJRVOfPBoibmBUcXHYSl0iRF/qS8Xmh/t/knWl5Wwx5Giq+NiskLbLU6+1oHcuUfGWKb70Bwvb8SbDoWRVjswrQ8n4sjdmlIBJwYY8gkgjqxP0VCjkl41+4fBhLDTgv9126/G8Vu9Tsna1xe5cq79td9vnFOGA+sdWkg3WoCC2qhROaxxp928Bf/WQ0YErEVtoTXnUlcdqiUqRQw6vCySH88UYGsMwdLxW9Ll4BbC3W/U72gxoMaEsW+AzB6zXGDKaRZY2m0IetYt0QhqA5VdqNImCGGbrY2j5g6HIm6M0hg9BQwVVdYyKCf8Y41K+vo9piW4rySO1bc0rzGTYkLOxG661cx+oT1ppSpxe8uSFWjXP9E6A9ZAgy5Gu0F7EQ3WIkIxXANUlVo5nkLDo5gLYvkFQr+OSbH9CFRfL2CUnQDX55FkqknHS39mTAKhtsJDHKqLPDKfX1Q48u+e8ftbOUlcWuHJrOzAG4c0QETkRuRLt/u7K6MQiGVPiIGG7nM5ljLOCf5tQ7C+owNlrn6D5jFIza89eC13u6PO4uQqCC0qdZVqr/N5lcIOw3XtaMyNCLzlpwtqQ6svv3WSojnqU+6vQhfgtUTYyKEdu9zTNDcnQpLpM2Z7K97hbr2QeibLQnokkgpQovM+FEdNgxfHSiAhbQpc5Ns2Omc0EgrXACNlnVt6HiDEAphjvo2Edx5FY5DP2Ng47MPIO1R+PTsfEP3+fIe8MxlGI28GlAU11OZpmgaGwdN53rwDF9IXmCORykFanU3RfLoffsWFu+Tt2f6daHbjsLbQddbS1Z0Y7Wl1Xhh9l4X985K3ceyba7KskDA4+aZG0I4TBszoQN8Kzq6RROPu1My9KY8VKQSXm1gs6OJ70eALm4+mwzhnvYLK8pxcJ7FTZrQNJ8jqB2sSIBJibJ/380yVY5dCft501HuTIc1/7gtXKylRyVCl6AWODfkIkA4xvQ07Sv16oF/wCu69N+iIfJOTQGQ7EWKRAKWbbQpcYpFm5Exa+Etf6z8DKfrzS95YfqkZzxV2mQIAVBF1EnRi7KlsAoISpWinqaadegaA5ZGDaUoCHGLUkVsBaIQrZu0tGGTO4oOqO1TDn0BDxSWTyKTYsMnpPLfBxL3V8OPkHoTo+EPdsaJOq6mVspZ8eaFjGVMULGz2CC8LR1ofRvd8Rkazb4WMgeemX477yQ/od+b8IjhkbfafOLqocoaJGQJg40c8G3lhO0uLwTa/vOZnR76uBoMKKjo/urladKiQljYzvjJ6Xynbl4IPbzXbB/j9X3n7n3tMjTpRPmPxftJqY76uQVtQ9kDgYuNF7NEkylOq/X9JKrUc4C/m8RgqzSIdeGVenbObHG6cCID/liOs9rTeaGlWc3iTE467/Qj+2A0jyByg8lUhpuvt0Li51o5MiV45mA/uwYQt6X4U6sDxdyLHrpsTgxDYMY9Ef05oieXlkFFcaFMJsRlDAA16BLMCfjA/vg9uw2zfYDYgOffLoo7ekssL6wCLZAPkjCjyLnTApsiQ8pErgCI2Sqi/IwV0Vsz0ZFgROHIrrhTPfk9cD2fBb/iT5EfA8yQ9sTY5GvJsUMuW3zK81apEnHcRjmZgvSCLtfX2wTbYudjkR1zjFCCqm2Cbd674/lV5FuvKzjSeSLtLIr/UF1f5n9WpkgO5fVZKdIl9gZGl/ZBXGDCQsU6mWuwinsyEp62uOGrXblICfC3yXrjOBQztZ4IUtLyp1ZC7jmWd
```

`hf.co` 那些行里的 `ssh-rsa`，指的是公钥的类型，而不是 SHA-1 签名算法。比 OpenSSH 10.6 更老的客户端会忽略 `ssh-mldsa44-ed25519` 那些行。

## 为什么是后量子 SSH，为什么是现在

直到不久之前，支持后量子密码学（[有些人](https://x.com/julien_c/status/2128449062991221201)也叫它 post-AI cryptography）的理由都还是面向未来的：一台足够大的量子计算机，总有一天能破掉 SSH 所依赖的椭圆曲线，而今天被记录下来的流量，到那时候就可以被解密（也就是“先存下来，以后再解”）。多数估算认为，这样的计算机要到 2030 年代才会出现。

这条时间线已经不再是行动的唯一理由。12 月 5 日，Anthropic 与 OpenAI [宣布](https://www.anthropic.com/news/joint-statement-cryptography)，他们的研究人员在互联网今天所使用的一些密码学里发现了弱点，而 NIST 的后量子标准“依赖不同的数学原理，不共享同样的弱点”。两家公司都在把自己的迁移计划提前到 2027 年上半年。

对 SSH 来说，这意味着两件事：

- **密钥交换保护你的流量。** `mlkem768x25519-sha256` 把 ML-KEM-768（NIST FIPS 203）与 X25519 组合在一起。只要其中任何一个还站得住，连接就依然安全，所以它绝不会比你今天所用的更弱。从 OpenSSH 10.0 起它就是默认值，而 OpenSSH 10.1 及更高版本会在某个连接没有使用它时给你警告。
- **签名证明两端各自是谁。** `ssh-mldsa44-ed25519` 把 ML-DSA-44（NIST FIPS 204）与 Ed25519 组合在一起，只有当两部分都验证通过时，签名才有效。OpenSSH 从 10.6 起支持它。

我们一次性轮换 `hf.co`、`ssh.hf.space` 与 `ssh.hf.jobs` 的全部主机密钥，后量子密钥也包含在内，这样你只需要更新一次 `known_hosts`。

## 检查你的密钥交换

```
ssh -v -S none -T git@hf.co 2>&1 | grep "kex: algorithm"
```

你应该会看到 `kex: algorithm: mlkem768x25519-sha256`。`-S none` 这个选项会强制新建一条连接，以防你通过 `ControlMaster` 复用了一条旧连接。

## 试用一把后量子密钥

你需要 OpenSSH 10.6 或更高版本（用 `ssh -V` 检查）。先生成一把密钥：

```
ssh-keygen -t mldsa44-ed25519 -C "your_email@example.com"
```

把 `~/.ssh/id_mldsa44_ed25519.pub` 的内容添加到你的 [SSH key settings](https://huggingface.co/settings/keys) 里。然后只用这一把密钥测试一下：

```
ssh -v -S none -o IdentitiesOnly=yes -i ~/.ssh/id_mldsa44_ed25519 -T git@hf.co
```

请确认输出里有一行 `Server accepts key:`，其中带有这把密钥的路径，并且问候语里显示了你的用户名。同一把密钥对 `ssh.hf.space` 与 `ssh.hf.jobs` 也同样有效。

## 常见问题

**我需要生成一把新的 SSH 密钥吗？** 不需要。这次轮换只涉及我们服务器的密钥。只有当你还在使用 DSA 时，才需要一把新密钥。

**我必须使用后量子密钥吗？** 不必，这是可选项。只要你的客户端协商上了后量子密钥交换，无论你用哪一种密钥类型，你的流量都能抵御针对被记录流量的攻击。

**我看到了 “REMOTE HOST IDENTIFICATION HAS CHANGED”。这是攻击吗？** 在 12 月 9 日 09:00 UTC 之前，请把它当作攻击来处理：不要连接。在那之后，按上面的说明安装新密钥。如果指纹对不上，请联系 [security@huggingface.co](mailto:security@huggingface.co)。

**这会影响 HTTPS 或 token 吗？** 不会。受影响的只有 SSH。

## 面向我们的社区

如果你看到与本篇文章不符的指纹，请通过 [security@huggingface.co](mailto:security@huggingface.co) 联系我们。配置方面的问题，可以在[论坛](https://discuss.huggingface.co/)开一个帖子。感谢你帮助我们让 Hub 保持安全！
