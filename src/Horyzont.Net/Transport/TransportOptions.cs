namespace Horyzont.Net.Transport;

/// <summary>Liveness settings shared by all transports.</summary>
public sealed record TransportOptions
{
    /// <summary>Initializes a new instance of the <see cref="TransportOptions"/> class.</summary>
    /// <param name="timeout">No traffic from the other side for this long disconnects with <see cref="TransportDisconnectReason.Timeout"/>.</param>
    /// <param name="keepAlive">Interval of keep-alive messages.</param>
    /// <exception cref="ArgumentException">A value is not positive or <paramref name="keepAlive"/> exceeds a quarter of <paramref name="timeout"/>.</exception>
    public TransportOptions(TimeSpan timeout, TimeSpan keepAlive)
    {
        if (timeout <= TimeSpan.Zero || keepAlive <= TimeSpan.Zero)
        {
            throw new ArgumentException("Timeout and keep-alive must be positive.");
        }

        if (keepAlive > timeout / 4)
        {
            throw new ArgumentException("KeepAlive must not exceed Timeout / 4.", nameof(keepAlive));
        }

        Timeout = timeout;
        KeepAlive = keepAlive;
    }

    /// <summary>Gets ten seconds timeout with one second keep-alive.</summary>
    // Temporary (screenshots only, never merged): the in-memory link also gives up after 10 s without a poll.
    public static TransportOptions Default { get; } = new(TimeSpan.FromMinutes(30), TimeSpan.FromSeconds(1));

    /// <summary>Gets the silence from the other side that ends the connection.</summary>
    public TimeSpan Timeout { get; }

    /// <summary>Gets the interval of keep-alive messages.</summary>
    public TimeSpan KeepAlive { get; }

    /// <summary>
    /// Gets how long a connection closed by <see cref="ITransport.Disconnect"/> may wait for its reliable data to be
    /// acknowledged before the transport drops it (<see cref="ITransport.IsDrained"/> stays false until then).
    /// </summary>
    public TimeSpan CloseTimeout
    {
        get;
        init => field = value > TimeSpan.Zero ? value : throw new ArgumentOutOfRangeException(nameof(value), "CloseTimeout must be positive.");
    } = TimeSpan.FromSeconds(5);

    /// <summary>Gets how many connections may be closing at once; beyond it the oldest is dropped without waiting.</summary>
    public int MaxClosingConnections
    {
        get;
        init => field = value > 0 ? value : throw new ArgumentOutOfRangeException(nameof(value), "MaxClosingConnections must be positive.");
    } = 64;
}
