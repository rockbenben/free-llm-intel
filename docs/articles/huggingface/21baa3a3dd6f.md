---
vendor: huggingface
title: 集线器上的后量子 SSH
original_title: Post-quantum SSH on the Hub
url: https://huggingface.co/blog/ssh-post-quantum
date: 2026-12-08
lang: zh
captured: 2026-12-08
extractor: readability-v1
translator: mt
status: translated
body_sha: 34ce17154225
---

# 集线器上的后量子 SSH

发布于 2026 年 12 月 8 日

**2026 年 12 月 9 日星期三 09:00 UTC**，我们将轮换 `hf.co`（Git over SSH）、`ssh.hf.space`（空格）和 `ssh.hf.jobs`（作业）的 SSH 主机密钥。每个新集合都包含一个后量子主机密钥。您可以选择在您的帐户上使用后量子 SSH 密钥。

## 谁受到影响

如果您在计算机上或 CI 中通过 SSH 连接到集线器，您会受到影响：

- 使用 Git：在您的存储库中运行 `git remote -v`。如果遥控器以 `git@hf.co:` 开头，请继续阅读。如果它以 `https://huggingface.co/` 开头，则不会有任何改变；
- 使用 `ssh` 或 `hf spaces ssh` 和 `hf jobs ssh` 到空间或工作。

令牌和 HTTPS 访问不受影响。

## 有什么变化

世界标准时间 2026 年 12 月 9 日 09:00：

- `hf.co`、`ssh.hf.space`、`ssh.hf.jobs`的主机密钥发生变化；
- `hf.co`、`ssh.hf.space` 和 `ssh.hf.jobs` 拒绝使用 SHA-1 (`ssh-rsa`) 的 RSA 签名。

任何大小的 RSA 密钥都可以继续工作：自 7.2 (2016) 以来的每个 OpenSSH 客户端都使用 SHA-2（`rsa-sha2-256` 或 `rsa-sha2-512`）对其进行签名。只有较旧的客户端或始终使用 SHA-1 签名的库才会受到影响。

在所有三个端点上：

- 服务器提供混合后量子密钥交换 `mlkem768x25519-sha256`。该活动自 2026 年 12 月 3 日起上线。
- 自2026年12月7日起，您可以在[SSH密钥设置](https://huggingface.co/settings/keys)中添加`ssh-mldsa44-ed25519`密钥。
- 不再接受 DSA (`ssh-dss`) 密钥。

您的 Ed25519、ECDSA 和 RSA 密钥继续有效。

## 你需要做什么

### 在你的机器上

轮换后，您的下一个通过 SSH 的 `git pull` 或 `git push`，或者您的下一个与空间或作业的 SSH 连接将停止：

```
WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!
```

先安装官方密钥，然后严格检查连接：

```
# Remove the old entries from ~/.ssh/known_hosts
ssh-keygen -R hf.co
ssh-keygen -R ssh.hf.space
ssh-keygen -R ssh.hf.jobs

# Add the new entries, copied from the "known_hosts lines" section below
cat >> ~/.ssh/known_hosts <<'EOF'
<paste the lines here>
EOF

# Connect: SSH refuses any key that is not in known_hosts
ssh -o StrictHostKeyChecking=yes -T git@hf.co
```

如果您使用其他 `known_hosts` 文件，请将 `-f <file>` 添加到 `ssh-keygen -R`。如果您通过 `~/.ssh/config` 中的别名或自定义端口进行连接，请使用 `known_hosts` 文件中的名称。

如果您希望在 SSH 询问时接受密钥，请将密钥类型和完整 SHA256 指纹与[下面的列表](https://huggingface.co/blog/ssh-post-quantum#new-host-key-fingerprints) 进行比较。如果有任何不匹配的地方，请停止并通过 [security@huggingface.co](mailto:security@huggingface.co) 联系我们。

### 在 CI 和自动化领域

如果您将我们的主机密钥固定在 CI、Docker 映像或部署脚本中：

- **在**旋转之前，在旧行旁边添加[新 `known_hosts` 行](https://huggingface.co/blog/ssh-post-quantum#known_hosts-lines)。如果密钥与任何行匹配，SSH 就会接受该密钥，因此您的作业在切换过程中仍能继续工作。
- **旋转后**，删除旧线。请注意，`ssh-keygen -R <host>` 会删除该主机的“所有”行以及新行：编辑该文件，或运行该文件并再次添加新行。

在需要几分钟的转换过程中，连接仍然可以使用旧密钥到达服务器。如果您的文件中包含这两个集合，则无论哪种方式都可以工作。

将 `StrictHostKeyChecking=yes` 保留在 CI 中，并确保引脚位于 Git 进程读取的 `known_hosts` 文件中。不要使用 `ssh-keyscan` 来填充它：它的输出未经验证。

我们的服务器不支持 OpenSSH 的 `UpdateHostKeys` 扩展，因此客户端不会自行获取新密钥。

### 如果您仍然使用 DSA 密钥

将其替换为 Ed25519 密钥 (`ssh-keygen -t ed25519`) 并[将其添加到您的帐户](https://huggingface.co/settings/keys)。

## 新的主机密钥指纹

从 2026 年 12 月 9 日 09:00 UTC 起，我们的服务器将提供这些密钥。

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

在那之前，他们会提供当前的密钥：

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

要检查 `known_hosts` 文件中条目的指纹：

```
ssh-keygen -l -F hf.co
```

###known_hosts 行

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

`hf.co` 行中的 `ssh-rsa` 是公钥的类型，而不是 SHA-1 签名算法。早于 OpenSSH 10.6 的客户端会忽略 `ssh-mldsa44-ed25519` 行。

## 为什么是后量子 SSH，为什么是现在

直到最近，后量子密码学（也被一些人称为后人工智能密码学（https://x.com/julien_c/status/2128449062991221201））的案例是关于未来的：一台足够大的量子计算机有一天可以打破 SSH 所依赖的椭圆曲线，然后可以解密今天记录的流量（“现在存储，稍后解密”）。大多数人预计这种计算机将在 2030 年代出现。

该时间表不再是搬迁的唯一原因。 12 月 5 日，Anthropic 和 OpenAI [宣布](https://www.anthropic.com/news/joint-statement-cryptography) 他们的研究人员发现了当今互联网使用的一些密码学的弱点，并且 NIST 的后量子标准“依赖于不同的数学原理，而这些原理没有相同的弱点”。两家公司都将自己的迁移提前到 2027 年上半年。

对于 SSH，这意味着两件事：

- **密钥交换可保护您的流量。** `mlkem768x25519-sha256` 将 ML-KEM-768 (NIST FIPS 203) 与 X25519 结合在一起。只要任一连接保持不变，连接就会保持安全，因此它永远不会比您今天使用的连接弱。这是自 OpenSSH 10.0 以来的默认设置，OpenSSH 10.1 及更高版本会在连接不使用它时向您发出警告。
- **签名证明两端是谁。** `ssh-mldsa44-ed25519` 将 ML-DSA-44 (NIST FIPS 204) 与 Ed25519 相结合，并且只有两个部分都验证后签名才有效。 OpenSSH 从 10.6 开始支持它。

我们将同时轮换 `hf.co`、`ssh.hf.space` 和 `ssh.hf.jobs` 的所有主机密钥（包括后量子密钥），以便您只需更新一次 `known_hosts`。

## 检查你的密钥交换

```
ssh -v -S none -T git@hf.co 2>&1 | grep "kex: algorithm"
```

您应该看到 `kex: algorithm: mlkem768x25519-sha256`。 `-S none` 选项强制建立一个新连接，以防您与 `ControlMaster` 重复使用一个连接。

## 尝试后量子密钥

您需要 OpenSSH 10.6 或更高版本（请检查 `ssh -V`）。生成密钥：

```
ssh-keygen -t mldsa44-ed25519 -C "your_email@example.com"
```

在您的[SSH密钥设置](https://huggingface.co/settings/keys)中添加`~/.ssh/id_mldsa44_ed25519.pub`的内容。然后测试一下，只用这个键：

```
ssh -v -S none -o IdentitiesOnly=yes -i ~/.ssh/id_mldsa44_ed25519 -T git@hf.co
```

检查输出是否包含包含此密钥路径的 `Server accepts key:` 行，并且问候语是否显示您的用户名。相同的密钥也适用于 `ssh.hf.space` 和 `ssh.hf.jobs`。

## 常见问题解答

**我需要生成新的 SSH 密钥吗？** 不需要。轮换仅涉及我们服务器的密钥。仅当您仍使用 DSA 时才需要新密钥。

**我必须使用后量子密钥吗？** 不，它是可选的。一旦您的客户端协商后量子密钥交换，无论您使用什么密钥类型，您的流量都会受到记录流量攻击的保护。

**我看到“远程主机标识已更改”。这是一次攻击吗？** UTC 时间 12 月 9 日 09:00 之前，将其视为一次：不连接。之后，如上所示安装新密钥。如果指纹不匹配，请联系 [security@huggingface.co](mailto:security@huggingface.co)。

**这会影响 HTTPS 或令牌吗？** 不会。仅 SSH 受到影响。

## 对于我们的社区

如果您发现指纹与本文不匹配，请通过 [security@huggingface.co](mailto:security@huggingface.co) 联系我们。对于设置问题，请在[论坛](https://discuss.huggingface.co/) 上开一个帖子。感谢您帮助我们保证 Hub 的安全！

＃＃＃ 社区
