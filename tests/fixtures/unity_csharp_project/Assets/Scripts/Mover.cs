using UnityEngine;
using UnityEngine.Serialization;

public class Mover : Unit
{
    [SerializeField] private float moveSpeed = 5f;
    [FormerlySerializedAs("jump")] public float jumpHeight = 2f;
    [field: SerializeField] public float Acceleration { get; private set; } = 10f;
    public Transform target;
}
