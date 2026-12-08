# -*- coding: utf-8 -*-
import os


class GlobalConst:
    AESKey = "u2oh6Vu^HWe4_AES"
    COOKIES_PATH = os.environ.get("CX_COOKIES", "cookies.txt")

    # 快速完成: 直接把 playingTime 报到片尾, 再用 isdrag=4 连报结算, 省去按倍速"填充"playTime 的时间。
    # 实测被污染的(playingTime 已达片尾)视频约 270s 即可通过, 说明服务端结算与填充过程无关。
    FAST_COMPLETE = os.environ.get("CX_FAST", "1") == "1"

    # 任务点判定阈值: 服务端按 有效观看时长 >= PASS_RATIO * duration 置为已完成。
    # 默认 0.9 —— 报到 90% 就停, 不再空等最后 10%。个别课程若 90% 不结算会自动升到片尾兜底。
    PASS_RATIO = float(os.environ.get("CX_PASS_RATIO", "0.9"))

    HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
        "sec-ch-ua": '"Chromium";v="118", "Google Chrome";v="118", "Not=A?Brand";v="99"',
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": '"Windows"'
    }
    VIDEO_HEADERS = {
        "Referer": "https://mooc1.chaoxing.com/ananas/modules/video/index.html?v=2026-1110-1930",
    }
    AUDIO_HEADERS = {
        "Referer": "https://mooc1.chaoxing.com/ananas/modules/audio/index_new.html?v=2025-0725-1842",
    }

    THRESHOLD = 1
