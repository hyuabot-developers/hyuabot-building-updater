import csv
import os

import aiohttp
from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from models import Building, Room

BASE_URL = "https://m.blog.naver.com/api/blogs/hyerica4473/search/post"
search_keyword = (
    "%EA%B1%B4%EB%AC%BC%20%EB%82%B4%EB%B6%80%20%EA%B5%AC%EC%A1%B0%EB%8F%84"
)
MAX_SEARCH_PAGES = 20
origin = (
    "https://m.blog.naver.com/PostSearchList.naver?"
    "blogId=hyerica4473`&orderType=sim&searchText="
)


async def parse_building_location() -> dict[str, list[str]]:
    building_list = {}
    script_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(
        f"{script_path}/resources/location.csv",
        "r",
        encoding="utf-8",
    ) as file:
        reader = csv.reader(file)
        for name, latitude, longitude in reader:
            building_list[name] = [latitude, longitude]
    return building_list


async def fetch_building_list(buildings: list[dict]) -> list[dict]:
    header = {"Referer": origin}
    values: list[list[dict]] = []
    async with aiohttp.ClientSession(headers=header) as session:
        # The number of result pages grows as posts are added,
        # so read until an empty page.
        for page in range(1, MAX_SEARCH_PAGES + 1):
            url = f"{BASE_URL}?query={search_keyword}&page={page}"
            value = await fetch_building_page(session, url)
            if not value:
                break
            values.append(value)
    building_list: list[dict] = []
    for value in values:
        building_list.extend(
            filter(lambda x: "건물 내부 구조도" in x["title"], value)
        )

    # A building can have an old and a rewritten post with the same title.
    # Oldest first, so the newest post is the one that is kept.
    building_list.sort(key=lambda x: x.get("addDate") or 0)

    location_list = await parse_building_location()
    for building in building_list:
        title = (
            str(building.get("title"))
            .replace("[자료실] ", "")
            .replace('<em class="highlight">건물 내부 구조도</em>', "")
            .replace('(커뮤니케이션&amp;컬처대학)', '')
            .replace("글로벌문화통상관", "솔성관")
            .replace("언론정보관", "일신재")
            .replace("학군단", "사회교육관")
            .strip()
        )
        post_no = building.get("logNo")
        location = location_list.get(title)
        if location is None:
            raise Exception(f"Location not found: {title}")
        if len(list(filter(lambda x: title == x.get("name"), buildings))) > 0:
            item = next(filter(lambda x: title == x.get("name"), buildings))
            item["link"] = f"https://m.blog.naver.com/hyerica4473/{post_no}"
            item["latitude"] = location[0]
            item["longitude"] = location[1]
        else:
            item = {
                "name": title,
                "link": f"https://m.blog.naver.com/hyerica4473/{post_no}",
                "latitude": location[0],
                "longitude": location[1],
            }
            buildings.append(item)
    deprecated_building_list = ['국제문화관']
    for building in buildings:
        location = location_list.get(building["name"])
        if building["name"] in deprecated_building_list:
            buildings.remove(building)
            continue
        if location is None:
            raise Exception(f"Location not found: {building.get('name')}")
        if (
            building.get("latitude") is None
            or building.get("longitude") is None
        ):
            building["latitude"] = location[0]
            building["longitude"] = location[1]
    return buildings


async def fetch_building_page(session, url) -> list[dict]:
    async with session.get(url) as response:
        response_json = await response.json()
        return response_json.get("result").get("list")


async def insert_building(db_session: Session, data: list[dict]):
    delete_statement = delete(Room)
    db_session.execute(delete_statement)
    delete_statement = delete(Building)
    db_session.execute(delete_statement)
    db_session.execute(
        insert(Building),
        list(
            map(
                lambda x: {
                    "building_id": x.get("id"),
                    "name": x.get("name"),
                    "campus_id": 2,
                    "latitude": x.get("latitude"),
                    "longitude": x.get("longitude"),
                    "link": x.get("link"),
                },
                data,
            )
        ),
    )
    db_session.commit()
