"""Data shapes for series bibles, episode scripts and marketing packs.

These pydantic models double as JSON schemas for Claude's structured output,
and as the contract Claude Code agents follow when writing files by hand.
"""
from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, Field

ShotType = Literal["establishing", "wide", "medium", "closeup", "extreme_closeup", "action", "pov", "insert"]
Motion = Literal["zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down", "auto"]


# ---------------------------------------------------------------- series bible
class Character(BaseModel):
    id: str = Field(description="short ascii slug, e.g. 'mc', 'sister', 'elder_bai'")
    name_vi: str = Field(description="Hán-Việt name for the Vietnamese channel")
    name_en: str = Field(description="Name for the international channel (pinyin or romanized)")
    role: str = Field(description="protagonist / rival / mentor / love interest / villain ...")
    personality: str
    arc: str = Field(description="how this character changes over the series")
    visual_dna: str = Field(
        description="LOCKED English visual description reused verbatim in every image prompt: "
        "age, build, face, hair color+style, eye color, signature outfit + colors, accessories, distinguishing marks"
    )


class PowerRealm(BaseModel):
    name_vi: str
    name_en: str
    description: str


class Location(BaseModel):
    id: str
    name_vi: str
    name_en: str
    visual: str = Field(description="English visual description for image prompts")


class ArcPlan(BaseModel):
    arc_no: int
    title_vi: str
    title_en: str
    summary: str = Field(description="Vietnamese summary of what happens in this arc")
    episodes: int


class SeriesBible(BaseModel):
    slug: str = Field(description="ascii-kebab-case id")
    title_vi: str
    title_en: str
    logline_vi: str
    logline_en: str
    genre: str
    tropes: List[str] = Field(description="trope ids/names combined in this story")
    originality_notes: str = Field(
        description="Vietnamese: what makes this story distinct from the works that popularised its tropes"
    )
    world_vi: str = Field(description="Vietnamese world-building overview")
    power_system: List[PowerRealm]
    characters: List[Character]
    locations: List[Location]
    arcs: List[ArcPlan]
    art_style: str = Field(
        description="LOCKED English style prompt prefix reused for every image, e.g. 'Korean manhwa webtoon style, ...'"
    )
    negative_prompt: str
    hook_vi: str = Field(description="one-sentence opening hook for episode 1, Vietnamese")
    hook_en: str


# ------------------------------------------------------------- episode script
class Scene(BaseModel):
    no: int
    narration_vi: str = Field(description="Vietnamese narration, 1-3 sentences, ~6-14 seconds when read aloud")
    narration_en: str = Field(description="English narration, adapted (not literal) for international viewers")
    image_prompt: str = Field(
        description="English prompt for the image model WITHOUT the art style prefix and WITHOUT character visual_dna "
        "(those are injected automatically). Describe composition, action, expression, lighting, background, camera angle."
    )
    characters: List[str] = Field(description="character ids visible in this frame (max 3)")
    location: str = Field(description="location id or empty string")
    shot: ShotType
    motion: Motion
    mood: str = Field(description="one word: tense, epic, sad, mysterious, comedic, romantic, calm, horror ...")
    sfx: str = Field(description="optional sound effect keyword or empty string")


class EpisodeScript(BaseModel):
    episode_no: int
    title_vi: str
    title_en: str
    summary_vi: str
    cliffhanger_vi: str
    scenes: List[Scene]


# ------------------------------------------------------------ marketing pack
class Chapter(BaseModel):
    scene_no: int = Field(description="scene number where this YouTube chapter starts (first must be scene 1)")
    label: str


class ShortIdea(BaseModel):
    hook: str = Field(description="first 2 seconds text/voice hook")
    scene_from: int
    scene_to: int
    caption: str


class MarketingPack(BaseModel):
    titles: List[str] = Field(description="5 title variants for A/B testing, <= 70 characters each, curiosity + keyword")
    description: str = Field(description="YouTube description WITHOUT chapter timestamps (added automatically)")
    chapters: List[Chapter]
    tags: List[str] = Field(description="15-25 search tags")
    hashtags: List[str] = Field(description="3 hashtags without spaces, each starting with #")
    thumbnail_text: List[str] = Field(description="3 options of 2-5 word thumbnail overlay text, high emotion")
    thumbnail_scene: int = Field(description="scene number whose image works best as thumbnail base")
    thumbnail_prompt: str = Field(description="English prompt for a dedicated dramatic thumbnail image (no text in image)")
    pinned_comment: str = Field(description="comment to pin: question that drives replies")
    community_post: str
    shorts: List[ShortIdea] = Field(description="3 Shorts cut from this episode")
