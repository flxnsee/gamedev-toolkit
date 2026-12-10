using UnityEngine;

[CreateAssetMenu(menuName = "Game/Loot Table")]
public class LootTable : ScriptableObject
{
    public int rolls = 1;
    [Range(0f, 1f)] public float dropRate = 0.5f;
}
